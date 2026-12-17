from __future__ import annotations

import json
import time
import asyncio
import concurrent.futures
from typing import Any
from collections import Counter
from email.utils import formatdate
from collections.abc import Callable, Coroutine

import httpx2
import pytest

from tests import respx2
from openai import AsyncOpenAI, OpenAIError, APIStatusError, CallFinishedEvent
from openai.auth import azure_managed_identity_token_provider
from openai._exceptions import SubjectTokenProviderError
from examples.embedding_queue import Job, Scope, Budget, Result, Profile, QueueRunner, batches, duration

ORG = Scope("organization", "org-a")
PROJECT = Scope("project", "project-a")


def job(sdk: AsyncOpenAI, name: str, *, org: Scope = ORG, project: Scope = PROJECT, rate: str = "pool-a") -> Job:
    return Job(name, [[int(name)]], Profile(sdk, org.name, project.name, "key-a"), rate)


def embedding(index: int) -> dict[str, object]:
    return {"object": "embedding", "index": index, "embedding": [index + 0.5]}


def response(status: int = 200, code: str = "rate_limit_exceeded", **headers: str) -> httpx2.Response:
    if status != 200:
        return httpx2.Response(status, headers=headers, json={"error": {"code": code, "message": "synthetic failure"}})
    return httpx2.Response(
        200,
        json={
            "object": "list",
            "data": [embedding(0)],
            "model": "synthetic-embedding-model",
            "usage": {"prompt_tokens": 1, "total_tokens": 1},
        },
    )


def client(
    handler: Callable[[httpx2.Request], httpx2.Response]
    | Callable[[httpx2.Request], Coroutine[None, None, httpx2.Response]],
    key: str = "synthetic-key",
) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=key,
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler), trust_env=False),
    )


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        [embedding(0)],
        [embedding(0), embedding(0)],
        [embedding(0), embedding(2)],
        [embedding(-1), embedding(0)],
        [embedding(0), embedding(1), embedding(2)],
        [embedding(0), {"index": 1}],
        [embedding(0), {"index": 1, "embedding": []}],
        [embedding(0), {"index": 1, "embedding": [None]}],
        [embedding(0), {"index": 1, "embedding": ["not-a-number"]}],
        [embedding(0), {"index": 1, "embedding": [0.5, True]}],
        [embedding(0), {"index": 1, "embedding": [float("nan")]}],
        [embedding(0), {"index": 1, "embedding": [float("inf")]}],
        [embedding(0), {"embedding": [0.5]}],
        [embedding(0), {"index": True, "embedding": [0.5]}],
    ],
)
async def test_unusable_embeddings_need_reconciliation(data: object) -> None:
    sends = 0

    def send(_: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        # The transport's JSON encoder rejects non-finite numbers before the SDK sees them.
        body = json.dumps({**response().json(), "data": data})
        return httpx2.Response(200, content=body, headers={"content-type": "application/json"})

    async with client(send) as sdk:
        runner = QueueRunner("synthetic")
        pair = Job("pair", [[1], [2]], Profile(sdk, ORG.name, PROJECT.name, "key"), "pool")
        result = (await runner.run([pair]))["pair"]
        assert result.state == "unknown"
        assert result.output is None and result.error is not None
        assert result.attempts == sends == 1
        with pytest.raises(RuntimeError):
            runner.resume_after_billing_change(ORG)
        runner.resume_after_billing_change(ORG, reconciled=[result])


async def test_complete_embeddings_can_arrive_out_of_order() -> None:
    data = [{**embedding(1), "embedding": [0, -1, 1.5]}, embedding(0)]
    async with client(lambda _: httpx2.Response(200, json={**response().json(), "data": data})) as sdk:
        pair = Job("pair", [[1], [2]], Profile(sdk, ORG.name, PROJECT.name, "key"), "pool")
        result = (await QueueRunner("synthetic").run([pair]))["pair"]
        assert result.state == "completed"
        assert result.output is not None
        assert [(row.index, row.embedding) for row in result.output.data] == [(1, [0, -1, 1.5]), (0, [0.5])]


async def test_subject_token_failure_does_not_strand_a_billing_pause() -> None:
    sends: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sends.append(json.loads(request.content)["input"][0][0])
        if sends[-1] == 3:
            return response(429, "billing_not_active", **{"x-should-retry": "false"})
        return response()

    # Keep both the token request and the embedding calls offline.
    unavailable = httpx2.MockTransport(lambda _: httpx2.Response(503))
    with httpx2.Client(transport=unavailable, trust_env=False) as identity:
        async with (
            AsyncOpenAI(
                workload_identity={
                    "identity_provider_id": "idp_test",
                    "service_account_id": "sa_test",
                    "provider": azure_managed_identity_token_provider(http_client=identity),
                },
                base_url="https://queue.test/v1",
                http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler), trust_env=False),
            ) as blocked,
            client(handler) as sdk,
        ):
            runner = QueueRunner("synthetic-embedding-model")
            results = await runner.run([job(blocked, "1"), job(sdk, "2", rate="other-pool")])
            assert results["1"].state == "failed"
            assert isinstance(results["1"].error, SubjectTokenProviderError)
            assert results["1"].attempts == 1
            assert "IMDS" not in repr(results["1"])
            assert results["2"].state == "completed"
            assert (await runner.run([job(sdk, "3")]))["3"].state == "paused"
            runner.resume_after_billing_change(ORG)
            assert (await runner.run([job(sdk, "4")]))["4"].state == "completed"
            assert sends == [2, 3, 4]


def key_store_error() -> APIStatusError:
    denial = response(429, "billing_not_active", **{"x-should-retry": "false"})
    denial.request = httpx2.Request("GET", "https://secrets.test/key")
    return APIStatusError("synthetic secret store rejection", response=denial, body=denial.json()["error"])


@pytest.mark.parametrize("failure", ["exchange", "refresh", "refresh_status", "transport"])
async def test_embedding_job_settles_on_exchange_error(respx2_mock: respx2.MockRouter, failure: str) -> None:
    sends: list[int] = []
    observed: list[int] = []

    async def on_finished(event: CallFinishedEvent) -> None:
        observed.append(event.attempts_sent)

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number == 1:
            if failure == "transport":
                raise OpenAIError("synthetic lost response")
            return response(401, "invalid_api_key")
        if number == 3:
            return response(429, "billing_not_active", **{"x-should-retry": "false"})
        return response()

    def subject_token() -> str:
        # A 429 from the credential store after a 401 is not an embedding rejection.
        if failure == "refresh_status" and 1 in sends:
            raise key_store_error()
        return "synthetic"

    exchange = [httpx2.Response(503)]
    if failure != "exchange":
        exchange.insert(0, httpx2.Response(200, json={"access_token": "synthetic", "expires_in": 3600}))
    route = respx2_mock.post("https://auth.openai.com/oauth/token").mock(side_effect=exchange)
    async with (
        AsyncOpenAI(
            workload_identity={
                "identity_provider_id": "idp_test",
                "service_account_id": "sa_test",
                "provider": {"get_token": subject_token, "token_type": "jwt"},
            },
            base_url="https://queue.test/v1",
            on_call_finished=on_finished,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler), trust_env=False),
        ) as blocked,
        client(handler) as sdk,
    ):
        runner = QueueRunner("synthetic-embedding-model")
        results = await runner.run([job(blocked, "1"), job(sdk, "2", rate="other-pool")])
        first = results["1"]
        assert results["2"].state == "completed"
        assert isinstance(first.error, OpenAIError)
        assert first.attempts == 1
        assert route.call_count == (2 if failure == "refresh" else 1)
        assert observed == [int(failure != "exchange")]
        assert (await runner.run([job(sdk, "3")]))["3"].state == "paused"
        if failure == "exchange":
            assert first.state == "failed"
            runner.resume_after_billing_change(ORG)
        else:
            assert first.state == "unknown"
            with pytest.raises(RuntimeError):
                runner.resume_after_billing_change(ORG)
            runner.resume_after_billing_change(ORG, reconciled=[first])
        assert (await runner.run([job(sdk, "4")]))["4"].state == "completed"
        assert sorted(sends) == ([2, 3, 4] if failure == "exchange" else [1, 2, 3, 4])


@pytest.mark.parametrize("observer", ["slow", "error", "cancel"])
async def test_record_billing_stop_before_observer(observer: str) -> None:
    sends: list[int] = []
    observed: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sends.append(json.loads(request.content)["input"][0][0])
        return response(429, "billing_not_active", **{"x-should-retry": "false"})

    async def finished(event: CallFinishedEvent) -> None:
        observed.append(event.attempts_sent)
        if observer == "cancel":
            raise asyncio.CancelledError
        if observer == "error":
            raise RuntimeError("synthetic telemetry failure")
        await asyncio.Event().wait()

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", deadline=0.1)
        progress: dict[str, Result] = {}
        jobs = [job(sdk.with_options(on_call_finished=finished), "1"), job(sdk, "2")]
        run = runner.run(jobs, workers=1, progress=progress)
        if observer == "cancel":
            with pytest.raises(asyncio.CancelledError):
                await run
            assert progress["2"].state == "unsent"
        else:
            await asyncio.wait_for(run, 2)
            assert progress["2"].state == "paused"
        assert progress["1"].state == "paused"
        assert isinstance(progress["1"].error, APIStatusError)
        assert runner.paused[ORG] == "billing_not_active"
        assert observed == [1]
        assert sends == [1]
        runner.resume_after_billing_change(ORG)


@pytest.mark.parametrize("stage", ["supplier", "deadline", "transport"])
async def test_timeout_claim_depends_on_embedding_send(stage: str) -> None:
    sends: list[int] = []
    observed: list[int] = []

    async def supply_key() -> str:
        if stage == "supplier":
            raise asyncio.TimeoutError("synthetic secret store timeout")
        if stage == "deadline":
            await asyncio.Event().wait()
        return "synthetic-key"

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number == 1:
            raise asyncio.TimeoutError("synthetic lost reply")
        return response(429, "billing_not_active", **{"x-should-retry": "false"})

    async with client(handler) as sdk:
        first = sdk.with_options(
            api_key=supply_key, on_call_finished=lambda event: observed.append(event.attempts_sent)
        )
        runner = QueueRunner("synthetic-embedding-model", deadline=0.1)
        results = await runner.run([job(first, "1"), job(sdk, "2")], workers=1)
        assert results["2"].state == "paused"
        if stage == "transport":
            assert sends == [1, 2]
            assert observed == [1]
            assert results["1"].state == "unknown"
            with pytest.raises(RuntimeError):
                runner.resume_after_billing_change(ORG)
            runner.resume_after_billing_change(ORG, reconciled=[results["1"]])
        else:
            assert sends == [2]
            assert observed == [0]
            assert results["1"].state == "failed"
            assert isinstance(results["1"].error, asyncio.TimeoutError)
            runner.resume_after_billing_change(ORG)


@pytest.mark.parametrize("failure", ["connect", "status", "transport"])
async def test_key_lookup_failure_does_not_cancel_other_pools(failure: str) -> None:
    sends: list[int] = []
    observed: list[int] = []
    unavailable = httpx2.ConnectError("synthetic secret store failure")
    rejected = key_store_error()

    async def supply_key() -> str:
        if failure == "connect":
            raise unavailable
        if failure == "status":
            raise rejected
        return "synthetic-key"

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number == 1:
            raise httpx2.ConnectError("synthetic transport failure")
        if number == 3:
            return response(429, "billing_not_active", **{"x-should-retry": "false"})
        return response()

    async with client(handler) as sdk:
        first = sdk.with_options(
            api_key=supply_key, on_call_finished=lambda event: observed.append(event.attempts_sent)
        )
        runner = QueueRunner("synthetic-embedding-model")
        results = await runner.run([job(first, "1"), job(sdk, "2", rate="other-pool")], workers=2)
        assert results["2"].state == "completed"
        assert results["1"].attempts == 1
        assert (await runner.run([job(sdk, "3")]))["3"].state == "paused"
        if failure == "transport":
            assert observed == [1]
            assert results["1"].state == "unknown"
            with pytest.raises(RuntimeError):
                runner.resume_after_billing_change(ORG)
            runner.resume_after_billing_change(ORG, reconciled=[results["1"]])
        else:
            assert observed == [0]
            assert results["1"].state == "failed"
            assert results["1"].error is (unavailable if failure == "connect" else rejected)
            assert "synthetic secret" not in repr(results["1"])
            runner.resume_after_billing_change(ORG)
        assert (await runner.run([job(sdk, "4")]))["4"].state == "completed"
        assert sorted(sends) == ([1, 2, 3, 4] if failure == "transport" else [2, 3, 4])


@pytest.mark.parametrize("retry", [False, True])
@pytest.mark.parametrize("cancel_supplier", [False, True])
async def test_cancelling_key_lookup_preserves_previous_outcome(retry: bool, cancel_supplier: bool) -> None:
    waiting = asyncio.Event()
    sends = 0

    async def supply_key() -> str:
        if retry and not sends:
            return "synthetic-key"
        if cancel_supplier:
            raise concurrent.futures.CancelledError
        waiting.set()
        await asyncio.Event().wait()
        raise AssertionError("expected cancellation")

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return response(503, **{"retry-after-ms": "0"})

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model")
        progress: dict[str, Result] = {}
        task = asyncio.create_task(runner.run([job(sdk.with_options(api_key=supply_key), "1")], progress=progress))
        if cancel_supplier:
            with pytest.raises(concurrent.futures.CancelledError):
                await task
        else:
            await asyncio.wait_for(waiting.wait(), 2)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        result = progress["1"]
        assert result.state == ("deferred" if retry else "unsent")
        assert sends == result.attempts == int(retry)
        if retry:
            assert isinstance(result.error, APIStatusError) and result.error.status_code == 503
        runner.resume_after_billing_change(ORG)


async def test_billing_pause_crosses_workers_and_projects_then_funded_resume() -> None:
    sends: Counter[str] = Counter()
    funded = False

    def handler(request: httpx2.Request) -> httpx2.Response:
        name = str(json.loads(request.content)["input"][0][0])
        sends[name] += 1
        if name == "1" and not funded:
            return response(429, "billing_not_active", **{"x-should-retry": "false"})
        return response()

    async with client(handler) as sdk, client(handler, key="synthetic-other-org-key") as other:
        runner = QueueRunner("synthetic-embedding-model", request_limit=1, window=0.2)
        pending = [
            job(sdk, "1"),
            job(sdk.with_options(project="synthetic-other-project"), "2", project=Scope("project", "other-project")),
            job(other, "3", org=Scope("organization", "other-org"), rate="other-pool"),
        ]
        results = await runner.run(pending)
        assert [r.state for r in (results["1"], results["2"], results["3"])] == ["paused", "paused", "completed"]
        assert sends == {"1": 1, "3": 1}
        assert isinstance(results["1"].error, APIStatusError)
        assert results["1"].error.status_code == 429
        assert results["1"].scope == ORG  # Select this account privately in the UI.
        assert ORG.name not in repr(results["1"])
        funded = True
        runner.resume_after_billing_change(ORG)
        restarted = await runner.run([j for j in pending if results[j.name].state == "paused"])
        assert all(r.state == "completed" for r in restarted.values())
        assert sends == {"1": 2, "2": 1, "3": 1}


@pytest.mark.parametrize(
    "code,stop,attempts,paused",
    [
        ("insufficient_quota", "false", 1, False),
        ("billing_not_active", "", 2, False),
        ("rate_limit_exceeded", "false", 1, False),
        ("rate_limit_exceeded", "", 2, False),
        ("flex_unavailable", "", 2, False),
        ("billing_not_active", "false", 1, True),
        ("organization_usage_limit_exceeded", "false", 1, True),
    ],
)
async def test_exact_billing_cause_and_trusted_stop(code: str, stop: str, attempts: int, paused: bool) -> None:
    sends = 0

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return response(429, code, **({"x-should-retry": stop} if stop else {}))

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", max_attempts=2)
        result = (await runner.run([job(sdk, "1")]))["1"]
        assert sends == result.attempts == attempts
        assert bool(runner.paused) == paused
        assert isinstance(result.error, APIStatusError) and result.error.status_code == 429


@pytest.mark.parametrize("status,code", [(429, "flex_unavailable"), (503, "server_is_overloaded")])
async def test_capacity_recovers_without_duplicate_completed_jobs(status: int, code: str) -> None:
    sends: Counter[int] = Counter()

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends[number] += 1
        return response(status, code) if number == 1 and sends[number] == 1 else response()

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model")
        results = await runner.run([job(sdk, "1"), job(sdk, "2"), job(sdk, "3")])
        assert all(r.state == "completed" for r in results.values())
        assert sends == {1: 2, 2: 1, 3: 1}


@pytest.mark.parametrize(
    "headers", [{"retry-after": "3600"}, {"x-ratelimit-reset-tokens": "1h"}, {"retry-after-ms": "3600000"}]
)
async def test_hint_longer_than_deadline_retains_original_error(headers: dict[str, str]) -> None:
    sends = 0

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return response(429, **headers)

    async with client(handler) as sdk:
        result = (await QueueRunner("synthetic-embedding-model", deadline=0.1).run([job(sdk, "1")]))["1"]
        assert sends == result.attempts == 1
        assert result.state == "failed"
        assert isinstance(result.error, APIStatusError) and result.error.status_code == 429


@pytest.mark.parametrize("request_limit,token_limit", [(1, 100), (10, 2)])
async def test_shared_request_and_token_reservations_before_dispatch(request_limit: int, token_limit: int) -> None:
    reservations: list[tuple[int, int]] = []

    def handler(_request: httpx2.Request) -> httpx2.Response:
        budget = runner.budgets["pool"]
        reservations.append((budget.requests, budget.tokens))
        return response()

    async with client(handler) as sdk:
        runner = QueueRunner(
            "synthetic-embedding-model", request_limit=request_limit, token_limit=token_limit, window=0.2
        )
        jobs = [Job(str(i), [[1, 2]], Profile(sdk, ORG.name, PROJECT.name, "key-a"), "pool") for i in range(3)]
        assert all(r.state == "completed" for r in (await runner.run(jobs)).values())
        assert reservations == [(1, 2)] * 3


async def test_late_wakeup_leaves_capacity_for_the_next_job(monkeypatch: pytest.MonkeyPatch) -> None:
    now = asyncio.get_running_loop().time()
    sends: list[int] = []

    async def wake_late(_delay: float) -> None:
        nonlocal now
        now += 5

    def handler(request: httpx2.Request) -> httpx2.Response:
        sends.append(json.loads(request.content)["input"][0][0])
        return response()

    monkeypatch.setattr(asyncio.get_running_loop(), "time", lambda: now)
    monkeypatch.setattr(asyncio, "sleep", wake_late)
    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", request_limit=1, token_limit=1, window=60, deadline=5)
        runner.budgets["pool-a"] = Budget(blocked_until=now + 1)
        results = await runner.run([job(sdk, "1"), job(sdk, "2")], workers=1)
        assert results["1"].state == "failed"
        assert results["1"].attempts == 0
        assert isinstance(results["1"].error, asyncio.TimeoutError)
        assert results["2"].state == "completed"
        assert sends == [2]


async def test_cancel_during_cooldown_retains_known_rejection() -> None:
    sent = asyncio.Event()
    sends = 0

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        sent.set()
        return response(503, **{"retry-after": "1"})

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model")
        progress: dict[str, Result] = {}
        task = asyncio.create_task(runner.run([job(sdk, "1")], progress=progress))
        await sent.wait()

        async def waiting_for_retry() -> None:
            while progress["1"].state != "deferred":
                await asyncio.sleep(0)

        await asyncio.wait_for(waiting_for_retry(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert sends == 1
        assert progress["1"].state == "deferred"
        assert isinstance(progress["1"].error, APIStatusError)


@pytest.mark.parametrize(
    "status, expected",
    [(429, "paused"), (503, "deferred"), (400, "failed"), (200, "completed")],
)
async def test_cancel_after_response_before_worker_resumes(status: int, expected: str) -> None:
    sends = 0

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        # Deliver the response synchronously, then cancel before the waiting worker wakes.
        asyncio.get_running_loop().call_soon(task.cancel)
        if status == 429:
            return response(429, "billing_not_active", **{"x-should-retry": "false"})
        return response(status, **{"retry-after": "60"})

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", deadline=120)
        progress: dict[str, Result] = {}
        task = asyncio.create_task(runner.run([job(sdk, "1")], progress=progress))
        with pytest.raises(asyncio.CancelledError):
            await task
        result = progress["1"]
        assert (result.state, result.attempts, sends) == (expected, 1, 1)
        if status == 200:
            assert result.output is not None
        else:
            assert isinstance(result.error, APIStatusError) and result.error.status_code == status
        if status in (429, 503):
            runner.deadline = 1
            next_result = (await runner.run([job(sdk, "2")]))["2"]
            assert next_result.state == ("paused" if status == 429 else "failed")
            assert sends == 1
        # A known outcome does not require manual reconciliation.
        runner.resume_after_billing_change(ORG)


@pytest.mark.parametrize("status", [200, 429])
async def test_response_during_deadline_cleanup_is_still_known(status: int) -> None:
    async def handler(_request: httpx2.Request) -> httpx2.Response:
        with pytest.raises(asyncio.CancelledError):
            await asyncio.Event().wait()
        # Simulate a transport that finished while processing the cancellation.
        return response(status, "billing_not_active", **{"x-should-retry": "false"})

    observed: list[int] = []

    async def finished(event: CallFinishedEvent) -> None:
        observed.append(event.attempts_sent)
        await asyncio.Event().wait()

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", deadline=0.1)
        run = runner.run([job(sdk.with_options(on_call_finished=finished), "1")])
        result = (await asyncio.wait_for(run, 2))["1"]
        assert observed == [1]
        assert (result.state, result.attempts) == ("completed" if status == 200 else "paused", 1)
        assert (ORG in runner.paused) == (status == 429)
        runner.resume_after_billing_change(ORG)


@pytest.mark.parametrize(
    "inputs, token_limit",
    [
        ([], 2),
        ([[]], 2),
        ([[1], [2, 3]], 2),
        ([[1]] * 2_049, 10_000),
        ([[1] * 8_193], 10_000),
        ([[1] * 7_500] * 40 + [[2]], 400_000),
    ],
    ids=["empty-batch", "empty-input", "over-budget", "input-count", "input-tokens", "request-tokens"],
)
async def test_reject_invalid_later_batch_before_dispatch(inputs: list[list[int]], token_limit: int) -> None:
    sends = 0

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return response()

    async with client(handler) as sdk:
        first = job(sdk, "1")
        invalid = Job("2", inputs, first.profile, first.rate_scope)
        runner = QueueRunner("synthetic-embedding-model", token_limit=token_limit)
        with pytest.raises(ValueError, match="Split whole inputs"):
            await runner.run([first, invalid], workers=1)
        assert sends == 0


def test_pack_whole_inputs_at_embedding_limits() -> None:
    labels = [[1]] * 2_048
    assert batches(labels + [[2]], 10_000) == [labels, [[2]]]
    full = [[1] * 7_500] * 40
    assert batches(full + [[2]], 400_000) == [full, [[2]]]
    longest = [1] * 8_192
    assert batches([longest], 10_000) == [[longest]]
    with pytest.raises(ValueError, match="individual input"):
        batches([longest + [1]], 10_000)


def test_split_between_inputs_without_mutation() -> None:
    inputs = [[1, 2], [3], [4, 5]]
    assert batches(inputs, 3) == [[[1, 2], [3]], [[4, 5]]]
    assert inputs == [[1, 2], [3], [4, 5]]
    with pytest.raises(ValueError, match="individual input"):
        batches([[1, 2, 3, 4]], 3)


async def test_key_pause_leaves_other_keys_in_same_project_running() -> None:
    denied_key = Scope("key", "key-a")
    other_key = Scope("key", "key-b")
    sends: Counter[int] = Counter()
    credentials: dict[int, str] = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends[number] += 1
        credentials[number] = request.headers["authorization"]
        if number == 1:
            return response(429, "api_key_spend_limit_exceeded", **{"x-should-retry": "false"})
        return response()

    async with client(handler) as sdk, client(handler, key="synthetic-other-key") as other:
        runner = QueueRunner("synthetic-embedding-model", request_limit=1, window=0.2)
        jobs = [
            Job(str(i), [[i]], Profile(other if key == other_key else sdk, ORG.name, PROJECT.name, key.name), "pool")
            for i, key in [(1, denied_key), (2, denied_key), (3, other_key)]
        ]
        results = await runner.run(jobs)
        assert results["1"].state == results["2"].state == "paused"
        assert results["3"].state == "completed"
        assert results["3"].output is not None
        assert sends == {1: 1, 3: 1}

        assert credentials == {1: "Bearer synthetic-key", 3: "Bearer synthetic-other-key"}
        assert "synthetic-other-key" not in repr(jobs[2].profile)


async def test_call_timeout_is_reported_without_replay_or_blocking_other_scope() -> None:
    sends: Counter[int] = Counter()

    async def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends[number] += 1
        if number == 1:
            await asyncio.sleep(1)
        return response()

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", deadline=0.05)
        results = await runner.run([job(sdk, "1"), job(sdk, "2", rate="other-pool")])
        assert results["1"].state == "unknown"
        assert isinstance(results["1"].error, asyncio.TimeoutError)
        assert results["2"].state == "completed"
        assert sends == {1: 1, 2: 1}


@pytest.mark.parametrize(
    "value,expected",
    [
        ("2", 2),
        ("1m2s", 62),
        ("200ms", 0.2),
        ("nonsense", None),
        ("nan", None),
        ("-1", None),
        ("Wed, 01 Jan 2020 00:00:00 GMT", 0),
        ("Wed Jan  1 00:00:00 2020", 0),
        ("\tWed Jan 01 00:00:00 2020 ", 0),
        ("Tue Jan  1 00:00:00 2020", None),
        ("Wed Dec  1 00:02:00 123", None),
        ("Wed Dec 01 00:02:00 123", None),
        ("Wed, 01 Jan 2020 00:00:00", None),
        ("Wed Jan 1 00:00:00 2020", None),
    ],
)
def test_delay_hints(value: str, expected: float | None) -> None:
    assert duration(value) == expected


async def test_millisecond_retry_hint_takes_precedence_over_seconds() -> None:
    sends = 0

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1:
            return response(429, **{"retry-after": "300", "retry-after-ms": "1"})
        return response()

    async with client(handler) as sdk:
        result = (await QueueRunner("synthetic-embedding-model", deadline=1).run([job(sdk, "1")]))["1"]
        assert result.state == "completed"
        assert sends == result.attempts == 2


@pytest.mark.parametrize("malformed", ["1ms", "1m2s", "Wed, 01 Jan 2020 00:00:00 GMT"])
async def test_malformed_millisecond_hint_does_not_override_seconds(malformed: str) -> None:
    sends = 0

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return response(429, **{"retry-after-ms": malformed, "retry-after": "3600"})

    async with client(handler) as sdk:
        result = (await QueueRunner("synthetic-embedding-model", deadline=0.1).run([job(sdk, "1")]))["1"]
        assert result.state == "failed"
        assert sends == result.attempts == 1


@pytest.mark.parametrize(
    "code,path",
    [
        ("billing_not_active", "/billing/overview"),
        ("organization_usage_limit_exceeded", "/organization/limits"),
        ("project_spend_limit_exceeded", "https://platform.openai.com/settings/"),
        ("api_key_spend_limit_exceeded", "/api-keys"),
    ],
)
async def test_concurrent_billing_denials_emit_one_actionable_notice(
    code: str, path: str, capsys: pytest.CaptureFixture[str]
) -> None:
    arrived = asyncio.Event()
    sends = 0

    async def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 2:
            arrived.set()
        await arrived.wait()
        return response(429, code, **{"x-should-retry": "false"})

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model")
        results = await runner.run([job(sdk, "1"), job(sdk, "2")])
        assert all(result.state == "paused" for result in results.values())
        assert sends == 2
        notice = capsys.readouterr().out
        assert notice.count("Paused") == 1
        assert notice.rstrip().endswith(path)
        assert code not in notice
        for result in results.values():
            assert result.scope is not None
            assert f"Paused {result.scope.kind}" in notice
            assert result.scope.name not in notice
            assert result.scope.name not in repr(result.scope)
            assert result.scope.name not in repr(job(sdk, "1").profile)
        assert "synthetic failure" not in notice


async def test_cancel_retains_completed_unknown_and_unsent_progress() -> None:
    active = asyncio.Event()
    closed = asyncio.Event()
    sends: list[int] = []

    async def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number == 2:
            active.set()
            try:
                await asyncio.Event().wait()
            finally:
                closed.set()
        return response()

    async with client(handler) as sdk:
        progress: dict[str, Result] = {}
        runner = QueueRunner("synthetic-embedding-model")
        task = asyncio.create_task(runner.run([job(sdk, str(i)) for i in (1, 2, 3)], workers=1, progress=progress))
        await active.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert closed.is_set()
        assert [progress[str(i)].state for i in (1, 2, 3)] == ["completed", "unknown", "unsent"]
        assert [progress[str(i)].attempts for i in (1, 2, 3)] == [1, 1, 0]
        assert progress["1"].output is not None
        assert sends == [1, 2]
        with pytest.raises(ValueError, match="fresh empty"):
            await runner.run([job(sdk, "3")], progress=progress)
        assert sends == [1, 2]


@pytest.mark.parametrize("workers", [2, 3])
async def test_concurrent_workers_share_capacity_but_other_pool_runs(
    monkeypatch: pytest.MonkeyPatch, workers: int
) -> None:
    entered = asyncio.Event()
    release = asyncio.Event()
    waiting_for_capacity = asyncio.Event()
    release_capacity = asyncio.Event()
    sends: list[int] = []
    original_sleep = asyncio.sleep

    async def controlled_sleep(delay: float) -> None:
        if delay > 100:
            waiting_for_capacity.set()
            await release_capacity.wait()
        else:
            await original_sleep(delay)

    monkeypatch.setattr("examples.embedding_queue.asyncio.sleep", controlled_sleep)

    async def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number == 1:
            entered.set()
            await release.wait()
        return response()

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", request_limit=1, token_limit=1, window=3600, deadline=7200)
        progress: dict[str, Result] = {}
        task = asyncio.create_task(
            runner.run([job(sdk, "1"), job(sdk, "2"), job(sdk, "3", rate="other")], workers=workers, progress=progress)
        )
        await asyncio.wait_for(entered.wait(), 1)
        await asyncio.wait_for(waiting_for_capacity.wait(), 1)

        async def independent_job_completed() -> None:
            while progress["3"].state != "completed":
                await original_sleep(0)

        try:
            await asyncio.wait_for(independent_job_completed(), 1)
            # The two pools may reach the transport in either order.
            assert sorted(sends) == [1, 3]
            assert progress["2"].state == "unsent"
        finally:
            # Explicitly refill the shared pool and wake its blocked reservation.
            runner.budgets["pool-a"].reset_at = 0
            release_capacity.set()
            release.set()
            results = await asyncio.wait_for(task, 1)
        assert sends[2:] == [2]
        assert all(result.state == "completed" for result in results.values())


async def test_resume_waits_for_matching_sends_and_fresh_denials_still_pause(
    capsys: pytest.CaptureFixture[str],
) -> None:
    entered, release = asyncio.Event(), asyncio.Event()
    sends: list[int] = []

    async def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number in (1, 2, 3):
            denial = response(429, "credit_balance_exhausted", **{"x-should-retry": "false"})
            if number == 1:
                entered.set()
                await release.wait()
            return denial
        if number == 5:
            return response(429, "organization_spend_limit_exceeded", **{"x-should-retry": "false"})
        return response()

    async with client(handler) as sdk, client(handler, key="synthetic-other") as other:
        runner = QueueRunner("synthetic-embedding-model")
        progress: dict[str, Result] = {}
        slow = asyncio.create_task(runner.run([job(sdk, "1")], progress=progress))
        try:
            await asyncio.wait_for(entered.wait(), 1)
            other_org = Scope("organization", "other")
            other_job = Job("3", [[3]], Profile(other, other_org.name, "other-project", "other-key"), "other")
            denial = await runner.run([job(sdk, "2"), other_job])
            assert denial["2"].scope == ORG
            assert denial["3"].scope == other_org
            runner.resume_after_billing_change(other_org)
            with pytest.raises(RuntimeError):
                runner.resume_after_billing_change(ORG)
            with pytest.raises(RuntimeError):
                runner.resume_after_billing_change(ORG, reconciled=[progress["1"]])
            assert (await runner.run([job(sdk, "4")]))["4"].attempts == 0
        finally:
            release.set()
            await slow
        assert progress["1"].state == "paused"
        assert capsys.readouterr().out.count("Paused ") == 2
        runner.resume_after_billing_change(ORG)
        assert (await runner.run([job(sdk, "4")]))["4"].state == "completed"
        assert (await runner.run([job(sdk, "5")]))["5"].scope == ORG
        assert (await runner.run([job(sdk, "6")]))["6"].attempts == 0
        assert sorted(sends) == [1, 2, 3, 4, 5]
        assert capsys.readouterr().out.rstrip().endswith("/organization/limits")


@pytest.mark.parametrize("cancel", [True, False], ids=["cancel", "disconnect"])
async def test_resume_requires_reconciliation_of_the_exact_unknown_send(cancel: bool) -> None:
    entered = asyncio.Event()
    sends: list[int] = []

    async def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number == 1:
            entered.set()
            if cancel:
                await asyncio.Event().wait()
            raise httpx2.ReadError("synthetic disconnect")
        if number == 2:
            return response(429, "billing_not_active", **{"x-should-retry": "false"})
        return response()

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model")
        progress: dict[str, Result] = {}
        task = asyncio.create_task(runner.run([job(sdk, "1")], progress=progress))
        await asyncio.wait_for(entered.wait(), 1)
        if cancel:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            await task
        assert progress["1"].state == "unknown"
        assert (await runner.run([job(sdk, "2")]))["2"].scope == ORG
        with pytest.raises(RuntimeError):
            runner.resume_after_billing_change(ORG)
        with pytest.raises(RuntimeError):
            runner.resume_after_billing_change(ORG, reconciled=[Result("unknown", 1)])
        assert (await runner.run([job(sdk, "3")]))["3"].attempts == 0
        # The operator has independently verified the first send. Never replay it.
        runner.resume_after_billing_change(ORG, reconciled=[progress["1"]])
        assert (await runner.run([job(sdk, "3")]))["3"].state == "completed"
        assert sends == [1, 2, 3]


async def test_saturated_pool_cannot_occupy_all_workers(monkeypatch: pytest.MonkeyPatch) -> None:
    release, independent_done = asyncio.Event(), asyncio.Event()
    original_sleep = asyncio.sleep
    sends: list[int] = []

    async def hold_capacity(delay: float) -> None:
        if delay > 100:
            await release.wait()
        else:
            await original_sleep(delay)

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number == 1:
            return response(429, **{"x-ratelimit-reset-tokens": "1h"})
        if len(sends) == 5:
            independent_done.set()
        return response()

    monkeypatch.setattr(asyncio, "sleep", hold_capacity)
    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", max_attempts=1, deadline=7200)
        assert (await runner.run([job(sdk, "1")]))["1"].state == "failed"
        jobs = [job(sdk, str(i), rate="pool-a" if i <= 10 else "other") for i in range(2, 15)]
        task = asyncio.create_task(runner.run(jobs, workers=3))
        try:
            await asyncio.wait_for(independent_done.wait(), 1)
            assert sorted(sends) == [1, 11, 12, 13, 14]
        finally:
            runner.budgets["pool-a"].blocked_until = 0
            release.set()
            results = await asyncio.wait_for(task, 1)
        assert all(r.state == "completed" and r.attempts == 1 for r in results.values())
        assert sorted(sends) == list(range(1, 15))


@pytest.fixture
async def advance_time(monkeypatch: pytest.MonkeyPatch) -> Callable[[float], None]:
    now = 0.0

    def advance(seconds: float) -> None:
        nonlocal now
        now += seconds

    async def sleep(delay: float) -> None:
        advance(delay)

    monkeypatch.setattr(asyncio.get_running_loop(), "time", lambda: now)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    monkeypatch.setattr("examples.embedding_queue.random.uniform", lambda _a, _b: 0.0)
    return advance


@pytest.mark.usefixtures("advance_time")
@pytest.mark.parametrize(
    "headers,wait",
    [
        ({"retry-after-ms": "1000", "retry-after": "10", "x-ratelimit-reset-requests": "1m0s"}, 1),
        ({"retry-after": "2", "x-ratelimit-reset-tokens": "1m0s"}, 2),
        ({"x-ratelimit-reset-project-tokens": "3s"}, 3),
        ({"x-ratelimit-reset-project-requests": "4s"}, 4),
        ({"retry-after": "0", "x-ratelimit-reset-tokens": "30s"}, 0),
        ({"x-ratelimit-reset-requests": "0s", "x-ratelimit-reset-tokens": "bad"}, 0.05),
    ],
)
async def test_retry_delay_before_full_reset(headers: dict[str, str], wait: float) -> None:
    sends: list[float] = []

    def handler(_request: httpx2.Request) -> httpx2.Response:
        sends.append(asyncio.get_running_loop().time())
        return response(429, **headers) if len(sends) == 1 else response()

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic", deadline=5)
        result = (await runner.run([job(sdk, "1")]))["1"]
        assert sends == [0, wait]
        assert result.state == "completed"


async def test_retry_wait_releases_workers_for_ready_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    both_waiting = asyncio.Event()
    sleep = asyncio.sleep
    waiting = 0
    sends: list[int] = []

    async def hold_retry(delay: float) -> None:
        nonlocal waiting
        if delay < 100:
            await sleep(delay)
            return
        waiting += 1
        if waiting == 2:
            both_waiting.set()
        await asyncio.Event().wait()

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        return response() if number == 3 else response(429, **{"retry-after": "3600"})

    monkeypatch.setattr(asyncio, "sleep", hold_retry)
    async with client(handler) as sdk:
        runner = QueueRunner("synthetic", deadline=7200)
        jobs = [job(sdk, str(i), rate=str(i)) for i in (1, 2, 3)]
        progress: dict[str, Result] = {}
        task = asyncio.create_task(runner.run(jobs, workers=2, progress=progress))
        try:
            await asyncio.wait_for(both_waiting.wait(), 2)
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert sorted(sends) == [1, 2, 3]
        assert progress["3"].state == "completed"
        assert progress["1"].state == progress["2"].state == "deferred"


@pytest.mark.parametrize("other_time,attempts", [(1, 2), (5, 1)])
async def test_requeued_job_keeps_deadline_and_attempt_limit(
    advance_time: Callable[[float], None], other_time: int, attempts: int
) -> None:
    sends: list[tuple[int, float]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append((number, asyncio.get_running_loop().time()))
        if number == 2:
            advance_time(other_time)
            return response()
        advance_time(1)
        return response(429, **{"retry-after": "1"})

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic", deadline=6, max_attempts=2, token_limit=1, window=3)
        results = await runner.run([job(sdk, "1"), job(sdk, "2", rate="other")], workers=1)
        # The retry must wait for the local refill at t=3 and cannot start at the original deadline.
        assert sends == [(1, 0), (2, 1)] + ([(1, 3)] if attempts == 2 else [])
        assert results["2"].state == "completed"
        result = results["1"]
        assert (result.state, result.attempts) == ("failed", attempts)
        assert isinstance(result.error, APIStatusError) and result.error.code == "rate_limit_exceeded"


@pytest.mark.usefixtures("advance_time")
async def test_requeued_job_obeys_billing_pause_from_another_pool() -> None:
    sends: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        number = json.loads(request.content)["input"][0][0]
        sends.append(number)
        if number == 1:
            return response(429, **{"retry-after": "1"})
        return response(429, "billing_not_active", **{"x-should-retry": "false"})

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic")
        results = await runner.run([job(sdk, "1"), job(sdk, "2", rate="other")], workers=1)
        assert sends == [1, 2]
        assert all(r.state == "paused" and r.scope == ORG and r.attempts == 1 for r in results.values())
        runner.resume_after_billing_change(ORG)


async def test_ready_pools_keep_submission_order() -> None:
    sends: list[int] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sends.append(json.loads(request.content)["input"][0][0])
        return response()

    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model")
        jobs = [job(sdk, str(i), rate=str((i - 1) // 2)) for i in range(1, 7)]
        results = await runner.run(jobs, workers=1)
        assert all(r.state == "completed" for r in results.values())
        assert sends == [1, 2, 3, 4, 5, 6]


@pytest.mark.parametrize("retry", [False, True])
@pytest.mark.parametrize("interruption", ["deadline", "pause", "cancel"])
async def test_admission_when_send_task_starts(monkeypatch: pytest.MonkeyPatch, interruption: str, retry: bool) -> None:
    loop = asyncio.get_running_loop()
    owner = asyncio.current_task()
    create_task = loop.create_task
    now = loop.time()
    sends = 0
    interrupted = False
    runner = QueueRunner("synthetic-embedding-model", deadline=1)
    progress: dict[str, Result] = {}

    def schedule(coro: Any, **kwargs: Any) -> asyncio.Task[Any]:
        nonlocal now, interrupted
        task = create_task(coro, **kwargs)
        # The worker has scheduled a send, but the SDK has not entered it yet.
        if not interrupted and asyncio.current_task(loop=loop) is not owner and sends == int(retry):
            interrupted = True
            if interruption == "deadline":
                now += 1
            elif interruption == "pause":
                runner.paused[ORG] = "billing_not_active"
            else:
                task.cancel()
        return task

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if retry and sends == 1:
            return response(429, **{"retry-after-ms": "0"})
        return response()

    monkeypatch.setattr(loop, "time", lambda: now)
    monkeypatch.setattr(loop, "create_task", schedule)
    monkeypatch.setattr("examples.embedding_queue.random.uniform", lambda _a, _b: 0.0)
    async with client(handler) as sdk:
        run = runner.run([job(sdk, "1")], workers=1, progress=progress)
        if interruption == "cancel":
            with pytest.raises(asyncio.CancelledError):
                await run
            expected = "deferred" if retry else "unsent"
        else:
            await run
            expected = "paused" if interruption == "pause" else "failed"
        assert interrupted
        result = progress["1"]
        assert result.state == expected
        if interruption == "pause":
            assert result.scope == ORG
        budget = runner.budgets.get("pool-a", Budget())
        assert (sends, result.attempts, budget.requests, budget.tokens) == (int(retry),) * 4
        if retry:
            assert isinstance(result.error, APIStatusError) and result.error.code == "rate_limit_exceeded"
        elif interruption == "deadline":
            assert isinstance(result.error, asyncio.TimeoutError)


@pytest.mark.parametrize("asctime", [True, False])
async def test_negative_milliseconds_fall_back_to_http_date(asctime: bool) -> None:
    future = time.time() + 120
    date = time.asctime(time.gmtime(future)) if asctime else formatdate(future, usegmt=True)
    sends = 0

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1:
            return response(429, **{"retry-after-ms": "-1", "retry-after": date})
        return response()

    async with client(handler) as sdk:
        result = (await QueueRunner("synthetic-embedding-model", deadline=1).run([job(sdk, "1")]))["1"]
        assert result.state == "failed"
        assert result.attempts == sends == 1
        assert isinstance(result.error, APIStatusError) and result.error.status_code == 429


@pytest.mark.parametrize("retry", [False, True], ids=["first", "retry"])
@pytest.mark.parametrize("refill", [False, True], ids=["scheduled", "refill"])
async def test_cancel_run_before_dispatch(monkeypatch: pytest.MonkeyPatch, retry: bool, refill: bool) -> None:
    waiting, release = asyncio.Event(), asyncio.Event()
    sleep = asyncio.sleep
    sends = 0

    async def hold_for_refill(delay: float) -> None:
        if delay > 100:
            waiting.set()
            await release.wait()
        else:
            await sleep(delay)

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if retry and sends == 1:
            return response(429, **{"retry-after-ms": "3600000" if refill else "0"})
        return response()

    monkeypatch.setattr(asyncio, "sleep", hold_for_refill)
    monkeypatch.setattr("examples.embedding_queue.random.uniform", lambda _a, _b: 0.0)
    async with client(handler) as sdk:
        runner = QueueRunner("synthetic-embedding-model", deadline=7200)
        loop = asyncio.get_running_loop()
        if refill and not retry:
            runner.budgets["pool-a"] = Budget(blocked_until=loop.time() + 3600)
        progress: dict[str, Result] = {}
        task = asyncio.create_task(runner.run([job(sdk, "1")], workers=1, progress=progress))
        await sleep(0)
        if refill:
            await asyncio.wait_for(waiting.wait(), 1)
            runner.budgets["pool-a"].blocked_until = 0
            release.set()
            task.cancel()
        elif retry:
            while progress["1"].state != "deferred" and not task.done():
                await sleep(0)
            task.cancel()
        else:
            # Cancel the public run after the worker schedules its first send.
            loop.call_soon(task.cancel)
        with pytest.raises(asyncio.CancelledError):
            await task
        result = progress["1"]
        budget = runner.budgets.get("pool-a", Budget())
        assert result.state == ("deferred" if retry else "unsent")
        assert (sends, result.attempts, budget.requests, budget.tokens) == (int(retry),) * 4
        if retry:
            assert isinstance(result.error, APIStatusError) and result.error.code == "rate_limit_exceeded"
