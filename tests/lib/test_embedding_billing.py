from __future__ import annotations

import json
import asyncio

import httpx2
import pytest

from openai import AsyncOpenAI, RateLimitError
from openai.lib.embedding_billing import BillingIssue, AsyncEmbeddingBilling


def client(transport: httpx2.MockTransport) -> AsyncOpenAI:
    return AsyncOpenAI(
        base_url="https://api.openai.com/v1",
        api_key="synthetic-secret",
        organization="org",
        project="a",
        http_client=httpx2.AsyncClient(transport=transport, trust_env=False),
    )


def answer() -> httpx2.Response:
    return httpx2.Response(200, json={"object": "list", "data": [{"index": 0, "embedding": [0.5]}]})


@pytest.mark.parametrize("code", ["billing_not_active", "credit_balance_exhausted"])
@pytest.mark.parametrize("stop", [False, True])
@pytest.mark.parametrize("probe", [False, True])
async def test_funding_pause_and_recovery(code: str, stop: bool, probe: bool) -> None:
    funded = False
    sent: list[str] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        name = json.loads(request.content)["input"]
        sent.append(name)
        if not funded and name != "other":
            return httpx2.Response(
                429,
                headers={"x-should-retry": "false"} if stop else {},
                json={"error": {"code": code, "message": "synthetic denial"}},
            )
        return answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        a = pool.bind(sdk, key_alias="key", verified_funding_source="shared")
        b = pool.bind(sdk.with_options(project="b"), key_alias="key", verified_funding_source="shared")
        c = pool.bind(sdk.with_options(project="c"), key_alias="key", verified_funding_source="separate")

        first = await a.create(input="first", timeout=2)
        assert isinstance(first, BillingIssue) and isinstance(first.error, RateLimitError)
        assert first.error.code == code
        assert first.state.path == ("org", "shared")
        assert first.state.kind == "funding"
        assert "https://" in first.guidance
        assert "shared" not in repr(first) and "synthetic" not in repr(first)
        assert bool(first.state.code) == stop
        hold = first.state if stop else pool.confirm_issue(first)
        assert hold is not None

        second, third, other = await asyncio.gather(
            b.create(input="second", timeout=2),
            a.create(input="third", timeout=2),
            c.create(input="other", timeout=2),
        )
        for waiting in (second, third):
            assert isinstance(waiting, BillingIssue) and waiting.error is None
            assert waiting.state is hold
        assert not isinstance(other, BillingIssue) and other.data[0].embedding == [0.5]
        assert sent == ["first", "other"]

        funded = True
        if not probe:
            assert pool.confirm_change(hold)
        out = await b.create(input="second", timeout=2, probe=hold if probe else None)
        assert not isinstance(out, BillingIssue) and out.data[0].embedding == [0.5]
        for name in ("first", "third"):
            out = await a.create(input=name, timeout=2)
            assert not isinstance(out, BillingIssue) and out.data[0].embedding == [0.5]
        assert sent == ["first", "other", "second", "first", "third"]
        assert sdk.max_retries == 2


def denial(code: str = "credit_balance_exhausted", *, stop: bool = True) -> httpx2.Response:
    return httpx2.Response(
        429,
        headers={"x-should-retry": "false"} if stop else {},
        json={"error": {"code": code, "type": "insufficient_quota"}},
    )


@pytest.mark.parametrize(
    ("code", "members"),
    [
        ("api_key_spend_limit_exceeded", [True, False, False, False]),
        ("project_spend_limit_exceeded", [True, True, False, False]),
        ("organization_spend_limit_exceeded", [True, True, True, False]),
    ],
)
async def test_cap_holds_only_matching_workers(code: str, members: list[bool]) -> None:
    sent = 0

    def respond(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sent
        sent += 1
        return denial(code) if sent == 1 else answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        a = pool.bind(sdk, key_alias="one")
        peers = [
            pool.bind(sdk.with_options(), key_alias="one"),
            pool.bind(sdk.with_options(api_key="synthetic-two"), key_alias="two"),
            pool.bind(sdk.with_options(project="b"), key_alias="one"),
            pool.bind(sdk.with_options(organization="other"), key_alias="one"),
        ]
        first = await a.create(input="denied", timeout=2)
        assert isinstance(first, BillingIssue) and first.error and first.error.code == code
        assert "spend-limits" in first.guidance
        results = await asyncio.gather(*(peer.create(input="next", timeout=2) for peer in peers))
        assert [isinstance(r, BillingIssue) and r.error is None for r in results] == members
        assert sent == 5 - sum(members)
        assert pool.confirm_change(first.state)
        assert not isinstance(await a.create(input="restored", timeout=2), BillingIssue)


@pytest.mark.parametrize("stop", [False, True])
async def test_unverified_payer_cannot_hold_funded_work(stop: bool) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        if json.loads(request.content)["input"] == "denied":
            return denial(stop=stop)
        return answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(sdk, key_alias="one")
        with pytest.raises(RateLimitError):
            await worker.create(input="denied", timeout=2)
        reply = await worker.create(input="funded", timeout=2)
        assert not isinstance(reply, BillingIssue) and reply.data[0].embedding == [0.5]


@pytest.mark.parametrize(
    "signal", ["data", "usage", "rate_limit", "retry", "mixed", "conflicting", "project", "duplicate"]
)
async def test_ambiguous_denial_keeps_the_original_error_and_never_blocks_a_peer(signal: str) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        if json.loads(request.content)["input"] == "peer":
            return answer()
        headers = [("x-should-retry", "false")]
        error = {"code": "credit_balance_exhausted", "type": "insufficient_quota"}
        body: dict[str, object] = {"error": error}
        if signal in ("data", "usage"):
            body[signal] = []
        elif signal == "rate_limit":
            error["type"] = "tokens"
        elif signal == "retry":
            headers = [("retry-after", "2")]
        elif signal == "mixed":
            headers.append(("retry-after-ms", "150"))
        elif signal == "conflicting":
            headers.append(("x-should-retry", "true"))
        elif signal == "project":
            headers.append(("openai-project", "other"))
        else:
            headers += [("openai-organization", "org")] * 2
        return httpx2.Response(429, json=body, headers=headers)

    async with client(httpx2.MockTransport(respond)) as sdk:
        worker = AsyncEmbeddingBilling(model="demo").bind(sdk, key_alias="one", verified_funding_source="a")
        with pytest.raises(RateLimitError) as info:
            await worker.create(input="first", timeout=2)
        assert info.value.code == "credit_balance_exhausted"
        assert "authorization" not in info.value.response.request.headers
        assert not isinstance(await worker.create(input="peer", timeout=2), BillingIssue)


@pytest.mark.parametrize("late", ["headerless", "auto", "probe"])
async def test_change_during_send_wins_over_old_signals(late: str) -> None:
    started, resume = asyncio.Event(), asyncio.Event()

    async def respond(request: httpx2.Request) -> httpx2.Response:
        if json.loads(request.content)["input"] == "late":
            started.set()
            await resume.wait()
            return answer() if late == "probe" else denial(stop=late == "auto")
        return denial()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(sdk, key_alias="one", verified_funding_source="balance")
        probe = None
        if late == "probe":
            old = await worker.create(input="denied", timeout=2)
            assert isinstance(old, BillingIssue)
            probe = old.state
        pending = asyncio.create_task(worker.create(input="late", timeout=2, probe=probe))
        await asyncio.wait_for(started.wait(), 1)
        before = worker.snapshot()["funding"]
        assert pool.confirm_change(before)
        if probe:
            fresh = await worker.create(input="new denial", timeout=2)
            assert isinstance(fresh, BillingIssue)
        resume.set()
        if late == "auto":
            with pytest.raises(RateLimitError):
                await pending
        elif late == "headerless":
            candidate = await pending
            assert isinstance(candidate, BillingIssue)
            assert pool.confirm_issue(candidate) is None
        else:
            result = await pending
            assert not isinstance(result, BillingIssue) and result.data[0].embedding == [0.5]
        assert bool(worker.snapshot()["funding"].code) == bool(probe)
        assert not pool.confirm_change(before)


@pytest.mark.parametrize("cancel", [False, True])
async def test_competing_probes_make_only_one_send(cancel: bool) -> None:
    started, resume = asyncio.Event(), asyncio.Event()
    sends = 0

    async def respond(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1:
            return denial()
        started.set()
        await resume.wait()
        return answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        a = pool.bind(sdk, key_alias="one", verified_funding_source="balance")
        b = pool.bind(sdk.with_options(project="b"), key_alias="two", verified_funding_source="balance")
        first = await a.create(input="first", timeout=2)
        assert isinstance(first, BillingIssue)
        running = asyncio.create_task(a.create(input="probe", timeout=2, probe=first.state))
        await asyncio.wait_for(started.wait(), 1)
        with pytest.raises(ValueError, match="pause"):
            await b.create(input="other probe", timeout=2, probe=first.state)
        other = await b.create(input="other probe", timeout=2, probe=b.snapshot()["funding"])
        assert isinstance(other, BillingIssue) and other.error is None
        if cancel:
            running.cancel()
            with pytest.raises(asyncio.CancelledError):
                await running
            assert isinstance(await b.create(input="later", timeout=2), BillingIssue)
            assert b.snapshot()["funding"].probed
        else:
            resume.set()
            reply = await running
            assert not isinstance(reply, BillingIssue) and reply.data[0].embedding == [0.5]
            assert not b.snapshot()["funding"].code
        assert sends == 2


@pytest.mark.parametrize("initial", ["credit_balance_exhausted", "project_spend_limit_exceeded"])
async def test_headerless_probe_can_report_an_independent_key_cap(initial: str) -> None:
    sent: list[str] = []
    cap = "api_key_spend_limit_exceeded"

    def respond(req: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(req.content)["input"])
        if len(sent) == 1:
            return denial(initial, stop=False)
        if len(sent) == 2:
            return denial(cap, stop=False)
        return answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        source = "shared" if initial == "credit_balance_exhausted" else None
        a = pool.bind(sdk, key_alias="one", verified_funding_source=source)
        b = pool.bind(sdk.with_options(api_key="synthetic-peer"), key_alias="two", verified_funding_source=source)
        first = await a.create(input="first", timeout=2)
        assert isinstance(first, BillingIssue)
        hold = pool.confirm_issue(first)
        assert hold is not None

        second = await a.create(input="probe", timeout=2, probe=hold)
        assert isinstance(second, BillingIssue) and isinstance(second.error, RateLimitError)
        assert second.code == second.error.code == cap
        assert second.state is a.snapshot()["key"] and second.state.code is None
        spent = b.snapshot()[hold.kind]
        assert spent.code == initial and spent.probed
        assert not pool.confirm_change(hold)
        blocked = await b.create(input="peer", timeout=2, probe=spent)
        assert isinstance(blocked, BillingIssue) and blocked.error is None

        key_hold = pool.confirm_issue(second)
        assert key_hold is not None
        assert pool.confirm_change(spent)
        peer = await b.create(input="peer", timeout=2)
        assert not isinstance(peer, BillingIssue) and peer.data[0].embedding == [0.5]
        blocked = await a.create(input="first", timeout=2)
        assert isinstance(blocked, BillingIssue) and blocked.state is key_hold and blocked.error is None
        assert pool.confirm_change(key_hold)
        assert pool.confirm_issue(second) is None
        for name in ("first", "probe"):
            result = await a.create(input=name, timeout=2)
            assert not isinstance(result, BillingIssue) and result.data[0].embedding == [0.5]
        assert sent == ["first", "probe", "peer", "first", "probe"]


@pytest.mark.parametrize(
    "outcome", ["billing", "headerless", "cap_with_output", "lost", "timeout", "partial", "unverified", "contradiction"]
)
async def test_unproven_probe_never_unlocks_or_retries(outcome: str) -> None:
    from openai import APIConnectionError, APIResponseValidationError

    sends = 0

    async def respond(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1 or outcome == "billing":
            return denial()
        if outcome == "headerless":
            return denial(stop=False)
        if outcome == "cap_with_output":
            return httpx2.Response(429, json={**answer().json(), **denial("api_key_spend_limit_exceeded").json()})
        if outcome == "lost":
            raise httpx2.ReadError("lost reply")
        if outcome == "timeout":
            await asyncio.Event().wait()
        if outcome == "partial":
            return httpx2.Response(200, json={"data": [{"index": 0, "embedding": [True]}]})
        if outcome == "contradiction":
            return httpx2.Response(200, json={**answer().json(), "error": {"code": "billing_not_active"}})
        response = answer()
        response.headers["openai-organization"] = "unknown name"
        return response

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(sdk, key_alias="one", verified_funding_source="balance")
        held = await worker.create(input="first", timeout=2)
        assert isinstance(held, BillingIssue)
        probe = worker.create(input="probe", timeout=0.05 if outcome == "timeout" else 2, probe=held.state)
        if outcome == "billing":
            assert isinstance(await probe, BillingIssue)
        elif outcome in ("headerless", "cap_with_output"):
            with pytest.raises(RateLimitError):
                await probe
            assert worker.snapshot()["key"].code is None
        elif outcome in ("unverified", "contradiction"):
            received = await probe
            assert not isinstance(received, BillingIssue) and received.data[0].embedding == [0.5]
        else:
            with pytest.raises((APIConnectionError, APIResponseValidationError, TimeoutError)):
                await probe
        current = worker.snapshot()["funding"]
        assert current.code and current.probed
        stopped = await worker.create(input="next", timeout=2, probe=current)
        assert isinstance(stopped, BillingIssue) and stopped.error is None
        assert sends == 2
        assert pool.confirm_change(current)


@pytest.mark.parametrize("project", ["a", None, "another"])
async def test_verified_name_needs_an_independent_project_echo(project: str | None) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        response = denial() if json.loads(request.content)["input"] == "denied" else answer()
        response.headers["openai-organization"] = "verified name"
        if project is not None:
            response.headers["openai-project"] = project
        return response

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(
            sdk, key_alias="one", verified_funding_source="balance", verified_organization_name="verified name"
        )
        if project != "a":
            with pytest.raises(RateLimitError):
                await worker.create(input="denied", timeout=2)
        else:
            first = await worker.create(input="denied", timeout=2)
            assert isinstance(first, BillingIssue)
            vector = await worker.create(input="probe", timeout=2, probe=first.state)
            assert not isinstance(vector, BillingIssue) and vector.data[0].embedding == [0.5]
        assert not worker.snapshot()["funding"].code


async def test_new_source_and_unrelated_pool_ignore_previous_pause() -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        return denial(stop=False) if json.loads(request.content)["input"] == "denied" else answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(sdk, key_alias="one", verified_funding_source="old")
        candidate = await worker.create(input="denied", timeout=2)
        assert isinstance(candidate, BillingIssue)
        other = AsyncEmbeddingBilling(model="demo")
        assert other.confirm_issue(candidate) is None
        hold = pool.confirm_issue(candidate)
        assert hold is not None
        assert not other.confirm_change(hold)
        new = pool.bind(sdk, key_alias="one", verified_funding_source="new")
        with pytest.raises(ValueError, match="pause"):
            await new.create(input="new work", timeout=2, probe=hold)
        assert not isinstance(await new.create(input="new work", timeout=2), BillingIssue)
        assert pool.confirm_change(hold)
        assert pool.confirm_issue(candidate) is None


async def test_cancellation_during_observation_cannot_lose_completed_probe() -> None:
    from openai import CallFinishedEvent

    events: list[CallFinishedEvent] = []
    started, finish = asyncio.Event(), asyncio.Event()

    def respond(request: httpx2.Request) -> httpx2.Response:
        return denial() if json.loads(request.content)["input"] == "denied" else answer()

    async def observe(event: CallFinishedEvent) -> None:
        events.append(event)
        if event.status_code == 200:
            started.set()
            await finish.wait()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(sdk.with_options(on_call_finished=observe), key_alias="one", verified_funding_source="a")
        held = await worker.create(input="denied", timeout=2)
        assert isinstance(held, BillingIssue)
        task = asyncio.create_task(worker.create(input="probe", timeout=2, probe=held.state))
        await started.wait()
        assert not task.cancel()
        finish.set()
        received = await task
        assert not isinstance(received, BillingIssue) and received.data[0].embedding == [0.5]
        assert [(event.status_code, event.attempts_sent) for event in events] == [(429, 1), (200, 1)]
        assert not worker.snapshot()["funding"].code


@pytest.mark.parametrize("batch", ["valid", "duplicate", "implicit_width", "mixed_width"])
async def test_intact_batch_probe_checks_indices_and_dimensions(batch: str) -> None:
    from openai import APIResponseValidationError, omit

    valid = batch in ("valid", "implicit_width")
    explicit = batch in ("valid", "duplicate")

    sends = 0

    def respond(request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1:
            return denial()
        payload = json.loads(request.content)
        assert payload["input"] == [[10], [20, 30]]
        assert payload.get("dimensions") == (1 if explicit else None) and payload["user"] == "demo"
        return httpx2.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [1.5]},
                    {
                        "index": 1 if batch == "duplicate" else 0,
                        "embedding": [0.5, 0.7] if batch == "mixed_width" else [0.5],
                    },
                ]
            },
        )

    async with client(httpx2.MockTransport(respond)) as sdk:
        worker = AsyncEmbeddingBilling(model="demo").bind(sdk, key_alias="one", verified_funding_source="balance")
        first = await worker.create(input="denied", timeout=2)
        assert isinstance(first, BillingIssue)
        probe = worker.create(
            input=[[10], [20, 30]], timeout=2, dimensions=1 if explicit else omit, user="demo", probe=first.state
        )
        if valid:
            output = await probe
            assert not isinstance(output, BillingIssue) and len(output.data) == 2
        else:
            with pytest.raises(APIResponseValidationError) as unknown:
                await probe
            assert len(unknown.value.response.json()["data"]) == 2
            assert worker.snapshot()["funding"].probed
        assert bool(worker.snapshot()["funding"].code) != valid
        assert sends == 2


async def test_alias_reuse_and_routing_changes_cannot_use_a_hold() -> None:
    async with client(httpx2.MockTransport(lambda _: denial())) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(sdk, key_alias="one", verified_funding_source="shared")
        first = await worker.create(input="first", timeout=2)
        assert isinstance(first, BillingIssue)
        with pytest.raises(ValueError, match="alias"):
            pool.bind(sdk.with_options(api_key="synthetic-other"), key_alias="one")
        with pytest.raises(ValueError, match="routing"):
            pool.bind(sdk.with_options(default_headers={"OpenAI-Project": "other"}), key_alias="one")
        with pytest.raises(ValueError, match="routing"):
            pool.bind(sdk.with_options(base_url="https://example.invalid/v1"), key_alias="one")
        sdk.api_key = "synthetic-replacement"
        with pytest.raises(ValueError, match="fixed"):
            await worker.create(input="unsent", probe=first.state, timeout=2)
        assert pool.confirm_change(first.state)


async def test_exception_from_transport_is_not_a_billing_response() -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        if json.loads(request.content)["input"] == "first":
            reply = denial()
            reply.request = request
            raise RateLimitError("callback", response=reply, body=reply.json()["error"])
        return answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        worker = AsyncEmbeddingBilling(model="demo").bind(sdk, key_alias="one", verified_funding_source="balance")
        with pytest.raises(RateLimitError, match="callback"):
            await worker.create(input="first", timeout=2)
        assert not isinstance(await worker.create(input="next", timeout=2), BillingIssue)


@pytest.mark.parametrize("late", ["confirmation", "stop", "probe"])
async def test_changed_binding_protects_previous_source_and_preserves_vectors(late: str) -> None:
    started, finish = asyncio.Event(), asyncio.Event()

    async def respond(request: httpx2.Request) -> httpx2.Response:
        job = json.loads(request.content)["input"]
        if job == "first":
            return denial(stop=late == "probe")
        if job == "in flight":
            started.set()
            await finish.wait()
            return denial() if late == "stop" else answer()
        return answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(sdk, key_alias="one", verified_funding_source="old")
        peer = pool.bind(sdk.with_options(project="b"), key_alias="two", verified_funding_source="old")
        previous = await worker.create(input="first", timeout=2)
        assert isinstance(previous, BillingIssue)
        pause = previous.state if late == "probe" else None
        task = asyncio.create_task(worker.create(input="in flight", timeout=2, probe=pause))
        await started.wait()
        new = pool.bind(sdk, key_alias="one", verified_funding_source="new")
        finish.set()
        if late == "stop":
            with pytest.raises(RateLimitError):
                await task
        else:
            paid = await task
            assert not isinstance(paid, BillingIssue) and paid.data[0].embedding == [0.5]
        assert pool.confirm_issue(previous) is None
        assert not isinstance(await new.create(input="new work", timeout=2), BillingIssue)
        with pytest.raises(ValueError, match="rebind"):
            await worker.create(input="stale", timeout=2)
        result = await peer.create(input="old source", timeout=2)
        assert isinstance(result, BillingIssue) == (late == "probe")


async def test_cancelled_observer_cannot_log_private_exception_text() -> None:
    import gc
    import concurrent.futures

    from openai import CallFinishedEvent

    notified = asyncio.Event()
    unhandled: list[object] = []

    def observe(_event: CallFinishedEvent) -> None:
        notified.set()
        raise concurrent.futures.CancelledError("synthetic private marker")

    loop = asyncio.get_running_loop()
    previous = loop.get_exception_handler()
    loop.set_exception_handler(lambda _, ctx: unhandled.append(ctx.get("exception")))
    try:
        async with client(httpx2.MockTransport(lambda _: answer())) as sdk:
            worker = AsyncEmbeddingBilling(model="demo").bind(
                sdk.with_options(on_call_finished=observe), key_alias="one"
            )
            received = await worker.create(input="job", timeout=2)
            assert not isinstance(received, BillingIssue) and received.data[0].embedding == [0.5]
            await asyncio.wait_for(notified.wait(), 1)
            await asyncio.sleep(0)
            gc.collect()
            assert not unhandled
    finally:
        loop.set_exception_handler(previous)


async def test_queue_can_retry_a_temporary_throttle_without_a_billing_pause() -> None:
    sent: list[str] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content)["input"])
        if len(sent) == 1:
            return httpx2.Response(
                429,
                headers={"retry-after-ms": "1"},
                json={"error": {"type": "requests", "code": "rate_limit_exceeded"}},
            )
        return answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        worker = AsyncEmbeddingBilling(model="demo").bind(sdk, key_alias="one", verified_funding_source="balance")
        with pytest.raises(RateLimitError) as rejected:
            await worker.create(input="job", timeout=2)
        assert sent == ["job"]
        assert rejected.value.code == "rate_limit_exceeded"
        # This known rejection has no output. The queue owns the retry and its delay.
        await asyncio.sleep(float(rejected.value.response.headers["retry-after-ms"]) / 1000)
        received = await worker.create(input="job", timeout=2)
        assert not isinstance(received, BillingIssue) and received.data[0].embedding == [0.5]
        assert sent == ["job", "job"]


@pytest.mark.parametrize("probe", [False, True])
async def test_final_sender_cannot_override_the_bound_credential(monkeypatch: pytest.MonkeyPatch, probe: bool) -> None:
    sent: list[str] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        job = json.loads(request.content)["input"]
        sent.append(job)
        if job == "denied" or request.headers["authorization"] != "Bearer synthetic-secret":
            return denial("api_key_spend_limit_exceeded")
        return answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        worker = AsyncEmbeddingBilling(model="demo").bind(sdk, key_alias="key")
        if probe:
            first = await worker.create(input="denied", timeout=2)
            assert isinstance(first, BillingIssue)
        before = worker.snapshot()["key"]
        with monkeypatch.context() as patch:
            patch.setenv("OPENAI_CUSTOM_HEADERS", "Authorization: Bearer synthetic-other")
            with pytest.raises(ValueError, match="routing"):
                await worker.create(input="unsent", timeout=2, probe=before if probe else None)
        assert "unsent" not in sent
        assert worker.snapshot()["key"] is before and not before.probed
        paid = await worker.create(input="unsent", timeout=2, probe=before if probe else None)
        assert not isinstance(paid, BillingIssue) and paid.data[0].embedding == [0.5]
        assert not worker.snapshot()["key"].code


@pytest.mark.parametrize("source", ["sdk", "http"])
async def test_query_defaults_preserve_a_matching_stop_and_probe(source: str) -> None:
    sent: list[str] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.url.params["tag"] == "worker"
        sent.append(json.loads(request.content)["input"])
        return denial() if len(sent) == 1 else answer()

    async with client(httpx2.MockTransport(respond)) as sdk:
        if source == "sdk":
            sdk = sdk.with_options(default_query={"tag": "worker"})
        else:
            sdk._client.params = httpx2.QueryParams(tag="worker")
        pool = AsyncEmbeddingBilling(model="demo")
        worker = pool.bind(sdk, key_alias="key", verified_funding_source="shared")
        peer = pool.bind(sdk.with_options(project="b"), key_alias="key", verified_funding_source="shared")
        held = await worker.create(input="denied", timeout=2)
        assert isinstance(held, BillingIssue)
        parked = await peer.create(input="unsent", timeout=2)
        assert isinstance(parked, BillingIssue) and parked.error is None
        paid = await peer.create(input="unsent", timeout=2, probe=held.state)
        assert not isinstance(paid, BillingIssue) and paid.data[0].embedding == [0.5]
        assert not worker.snapshot()["funding"].code and sent == ["denied", "unsent"]
