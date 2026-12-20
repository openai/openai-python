from __future__ import annotations

import json
import asyncio

import anyio
import httpx2
import pytest

from openai import RetryEvent, AsyncOpenAI, RateLimitError, CallFinishedEvent
from examples.embedding_queue import Result
from examples.responses_queue import Job, Pool
from tests.test_embedding_queue import advance_time as advance_time, run_with_jitter


def answer(text: str, status: str = "completed") -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "status": status,
            "output": [
                {
                    "id": "msg_demo",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": text, "annotations": []}],
                }
            ],
        },
    )


@pytest.mark.parametrize("requests,tokens,middle", [(2, 100, 4), (5, 40, 4), (5, 40, 24)])
async def test_workers_reserve_both_limits_and_deliver_independent_prompts(
    monkeypatch: pytest.MonkeyPatch, requests: int, tokens: int, middle: int
) -> None:
    pool = Pool(requests, tokens, window=0.2)
    # Put more full-window jobs ahead of c than there are free workers.
    between = [Job(name, middle, 16) for name in (["b1", "b2", "b3"] if middle == 24 else ["b"])]
    jobs = [Job("a", 4, 16), *between, Job("c", 4, 16), Job("intact", 100, 16)]
    sends: list[tuple[str, float]] = []
    two_in_flight = asyncio.Event()
    loop = asyncio.get_running_loop()

    async def reply(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        assert request.url.path == "/v1/responses" and body["max_output_tokens"] == 16
        sends.append((body["input"], loop.time()))
        if len(sends) == 2:
            two_in_flight.set()
        await two_in_flight.wait()
        return answer(body["input"])

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as sdk:

        async def run() -> dict[str, Result]:
            await pool.run(sdk, "synthetic", jobs, timeout=3)
            return {}  # The Responses queue keeps its results on the jobs.

        await run_with_jitter(monkeypatch, run(), jitter=(0.009,))

    expected = [job.prompt for job in jobs[:-1]]
    start = sends[0][1]
    assert sorted(prompt for prompt, _ in sends) == expected
    assert sends[-1][1] >= start + pool.window + 0.009
    if middle == 24:
        assert {prompt for prompt, _ in sends[:2]} == {"a", "c"}
        for refill, (_, sent_at) in enumerate(sends[2:], 1):
            assert sent_at >= start + refill * (pool.window + 0.009)
    assert jobs[-1].state == "blocked" and jobs[-1].prompt == "intact" and jobs[-1].attempts == 0
    assert [j.response.output_text for j in jobs if j.state == "completed" and j.response] == expected


@pytest.mark.parametrize(
    "headers",
    [
        {"retry-after-ms": "140", "x-ratelimit-reset-tokens": "1m"},
        {"retry-after-ms": "NaN", "retry-after": "0.14", "x-ratelimit-reset-requests": "1m"},
        {"x-ratelimit-reset-project-tokens": "140ms"},
        {"x-ratelimit-reset-project-tokens": "140ms", "x-should-retry": "invalid"},
    ],
)
async def test_cooldown_outlives_a_job_and_retries_reenter_the_pool(
    monkeypatch: pytest.MonkeyPatch, headers: dict[str, str]
) -> None:
    monkeypatch.setattr("examples.responses_queue.random.uniform", lambda _a, _b: 0.009)
    pool = Pool(requests=1, tokens=20, window=0.1)
    first, peer = Job("first", 4, 16), Job("peer", 4, 16)
    clock = asyncio.get_running_loop().time
    sends: list[float] = []
    notices: list[RetryEvent] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        assert request.headers["x-stainless-retry-count"] == "0"
        sends.append(clock())
        if len(sends) <= 2:
            hints = headers if len(sends) == 1 else {"retry-after-ms": "0", "x-should-retry": ""}
            error = {"code": "rate_limit_exceeded", "type": "tokens" if len(sends) == 1 else "requests"}
            return httpx2.Response(429, headers=hints, json={"error": error, "id": None, "output": None, "usage": None})
        return answer("peer")

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        on_retry=notices.append,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as sdk:
        start = clock()
        await pool.run(sdk, "synthetic", [first], timeout=3, attempts=1)
        await pool.run(sdk, "synthetic", [peer], timeout=3)

    assert len(sends) == 3 and not notices
    assert sends[1] >= sends[0] + 0.149
    assert sends[2] >= start + 2 * pool.window
    assert first.state == "rejected" and first.attempts == 1
    assert peer.state == "completed" and peer.attempts == 2 and peer.response and peer.response.output_text == "peer"


@pytest.mark.usefixtures("advance_time")
@pytest.mark.parametrize("header", ["retry-after", "retry-after-ms", "x-ratelimit-reset-tokens"])
@pytest.mark.parametrize("long_wait", [True, False], ids=["decimal", "exponent"])
async def test_large_delay_hints_pace_the_pool(header: str, long_wait: bool) -> None:
    sends: list[tuple[str, float]] = []
    jobs = [Job(name, 4, 16) for name in ("done", "denied", "peer")]

    def reply(request: httpx2.Request) -> httpx2.Response:
        prompt = json.loads(request.content)["input"]
        sends.append((prompt, asyncio.get_running_loop().time()))
        if len(sends) == 2:
            headers = {header: "9" * 400 if long_wait else "1e300", "x-ratelimit-reset-requests": "200ms"}
            return httpx2.Response(429, headers=headers, json={"error": {"code": "rate_limit_exceeded"}})
        return answer(prompt)

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as sdk:
        await Pool(5, 100).run(sdk, "synthetic", jobs, timeout=2, workers=1)

    assert sends[:2] == [("done", 0), ("denied", 0)]
    if long_wait:
        assert len(sends) == 2 and jobs[2].state == "unsent" and jobs[2].attempts == 0
        assert jobs[1].state == "rejected" and isinstance(jobs[1].error, RateLimitError)
    else:
        assert sorted(sends[2:]) == [("denied", 0.2), ("peer", 0.2)]
    for job in jobs[:1] if long_wait else jobs:
        assert job.state == "completed" and job.response and job.response.output_text == job.prompt


@pytest.mark.parametrize(
    "extra,kind",
    [
        ({"id": "resp_demo"}, "tokens"),
        ({"output": []}, "tokens"),
        ({"usage": {}}, "requests"),
        ({}, "insufficient_quota"),
    ],
)
async def test_conflicting_throttle_keeps_the_original_reply_without_replaying_or_blocking_a_peer(
    extra: dict[str, object], kind: str
) -> None:
    first, peer = Job("first", 4, 16), Job("peer", 4, 16)
    body = {"error": {"code": "rate_limit_exceeded", "type": kind}, **extra}
    sends: list[str] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        prompt = json.loads(request.content)["input"]
        sends.append(prompt)
        if len(sends) == 1:
            hints = {"x-request-id": "req_demo", "x-should-retry": "true", "retry-after-ms": "1"}
            if kind == "insufficient_quota":
                hints["retry-after-ms"] = "90000"
            return httpx2.Response(429, headers=hints, json=body)
        return answer(prompt)

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as sdk:
        pool = Pool(requests=3, tokens=60)
        await pool.run(sdk, "synthetic", [first, peer], workers=1, timeout=3)
        await pool.run(sdk, "synthetic", [first, peer], timeout=3)

    assert sends == ["first", "peer"]
    assert first.state == "unknown" and first.attempts == 1 and isinstance(first.error, RateLimitError)
    assert first.error.request_id == "req_demo" and first.error.response.json() == body
    assert peer.state == "completed" and peer.response and peer.response.output_text == "peer"


@pytest.mark.usefixtures("advance_time")
@pytest.mark.parametrize("veto,wait", [("false", True), (" FALSE ", False), ("true, false", True)])
async def test_only_explicit_throttles_are_retried_and_only_final_text_counts(
    monkeypatch: pytest.MonkeyPatch, veto: str, wait: bool
) -> None:
    monkeypatch.setattr("examples.responses_queue.random.uniform", lambda _a, _b: 0.009)
    jobs = [Job(name, 4, 16) for name in ("veto", "billing", "flex", "lost", "partial", "malformed", "peer")]
    sends: list[tuple[str, float]] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        prompt = json.loads(request.content)["input"]
        sends.append((prompt, asyncio.get_running_loop().time()))
        if prompt == "lost":
            raise httpx2.ReadError("lost synthetic reply")
        codes = {"veto": "rate_limit_exceeded", "billing": "credit_balance_exhausted", "flex": "flex_unavailable"}
        if prompt in codes:
            headers = {"retry-after": "120"}
            if prompt == "veto":
                headers = {"x-should-retry": veto}
                if wait:
                    headers["retry-after-ms"] = "300"
            return httpx2.Response(429, headers=headers, json={"error": {"code": codes[prompt]}})
        if prompt == "partial":
            return answer("partial", status="incomplete")
        if prompt == "malformed":
            return httpx2.Response(200, json={"status": "completed", "output": [None]})
        return answer(prompt)

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as sdk:
        pool = Pool(requests=10, tokens=200)
        await pool.run(sdk, "synthetic", jobs, workers=1, timeout=3)
        await pool.run(sdk, "synthetic", jobs, timeout=3)

    assert [prompt for prompt, _ in sends] == [job.prompt for job in jobs]
    assert sends[1][1] - sends[0][1] == pytest.approx(0.309 if wait else 0)
    assert jobs[0].attempts == 1 and isinstance(jobs[0].error, RateLimitError)
    assert [job.state for job in jobs] == [
        "rejected",
        "rejected",
        "rejected",
        "unknown",
        "incomplete",
        "unknown",
        "completed",
    ]
    assert jobs[-1].response and jobs[-1].response.output_text == "peer"


async def test_cancelled_worker_cannot_send_a_job_reported_as_unsent() -> None:
    jobs = [Job(name, 4, 16) for name in ("cancelled", "active", "later")]
    sends: list[str] = []
    active, settled = asyncio.Event(), asyncio.Event()

    async def reply(request: httpx2.Request) -> httpx2.Response:
        prompt = json.loads(request.content)["input"]
        sends.append(prompt)
        if prompt == "cancelled":
            await active.wait()
            raise asyncio.CancelledError
        if prompt == "active":
            active.set()
            try:
                await asyncio.Event().wait()
            finally:
                settled.set()
        return answer(prompt)

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as sdk:
        pool = Pool(requests=3, tokens=60)
        with pytest.raises(asyncio.CancelledError):
            await pool.run(sdk, "synthetic", jobs, workers=2, timeout=3)
        assert settled.is_set()
        assert [j.state for j in jobs] == ["unknown", "unknown", "unsent"]
        await pool.run(sdk, "synthetic", jobs, timeout=3)

    assert sorted(sends) == ["active", "cancelled", "later"]
    assert jobs[-1].state == "completed" and jobs[-1].response and jobs[-1].response.output_text == "later"


@pytest.mark.parametrize("stop", ["scope", "task"])
async def test_repeated_cancellation_releases_only_untouched_jobs(stop: str) -> None:
    jobs = [Job(name, 4, 16) for name in ("first", "active", "later")]
    sends: list[str] = []
    drained = asyncio.Event()

    async def reply(request: httpx2.Request) -> httpx2.Response:
        prompt = json.loads(request.content)["input"]
        sends.append(prompt)
        if prompt == "active":
            if stop == "scope":
                scope.cancel()
            else:
                run.cancel()
            try:
                await asyncio.Event().wait()
            finally:
                if stop == "task":
                    run.cancel()
                await asyncio.sleep(0)
                drained.set()
        return answer(prompt)

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as sdk:
        pool = Pool(requests=3, tokens=60)
        if stop == "scope":
            with anyio.CancelScope() as scope:
                await pool.run(sdk, "synthetic", jobs, workers=1, timeout=3)
            assert drained.is_set()
        else:
            run = asyncio.create_task(pool.run(sdk, "synthetic", jobs, workers=1, timeout=3))
            with pytest.raises(asyncio.CancelledError):
                await run

        assert [(j.state, j.attempts) for j in jobs] == [("completed", 1), ("unknown", 1), ("unsent", 0)]
        await pool.run(sdk, "synthetic", jobs, timeout=3)

    assert sends == ["first", "active", "later"]
    assert jobs[1].state == "unknown"
    assert [j.response.output_text for j in jobs if j.state == "completed" and j.response] == ["first", "later"]


@pytest.mark.parametrize("stop", ["reply", "late", "observer", "deadline"])
async def test_stop_keeps_received_text_without_starting_another_prompt(stop: str) -> None:
    jobs = [Job(name, 4, 16) for name in ("first", "later")]
    ready = asyncio.Event()
    sends: list[str] = []
    observed: list[CallFinishedEvent] = []

    async def reply(request: httpx2.Request) -> httpx2.Response:
        prompt = json.loads(request.content)["input"]
        sends.append(prompt)
        if prompt == "first" and stop in ("reply", "late"):
            ready.set()
            if stop == "late":
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.Event().wait()
        return answer(prompt)

    async def finished(event: CallFinishedEvent) -> None:
        observed.append(event)
        if stop in ("observer", "deadline") and len(observed) == 1:
            ready.set()
            await asyncio.Event().wait()

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        on_call_finished=finished,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as sdk:
        pool = Pool(requests=2, tokens=40)
        run = asyncio.create_task(pool.run(sdk, "synthetic", jobs, workers=1, timeout=0.5 if stop == "deadline" else 3))
        if stop == "deadline":
            await run
        else:
            await ready.wait()
            run.cancel()
            with pytest.raises(asyncio.CancelledError):
                await run
        assert sends == ["first"]
        assert jobs[0].state == "completed" and jobs[0].response and jobs[0].response.output_text == "first"
        assert jobs[1].state == "unsent" and jobs[1].attempts == 0
        await pool.run(sdk, "synthetic", jobs, timeout=3)

    assert sends == ["first", "later"]
    assert jobs[1].response and jobs[1].response.output_text == "later"
    assert [(event.outcome, event.attempts_sent) for event in observed] == [("success", 1), ("success", 1)]
