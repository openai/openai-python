from __future__ import annotations

import json
import asyncio
from types import SimpleNamespace
from typing import Any
from datetime import datetime, timezone

import httpx2
import pytest

from openai import AsyncOpenAI, APIStatusError, CallFinishedEvent, APIConnectionError
from examples import flex_queue


def error(status: int = 429, /, code: str = "flex_unavailable", **headers: str) -> httpx2.Response:
    return httpx2.Response(status, headers=headers, json={"error": {"code": code, "message": "Synthetic"}})


def success(status: str = "completed") -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "resp_synthetic",
            "object": "response",
            "created_at": 0,
            "model": "synthetic-model",
            "status": status,
            "output": [],
        },
    )


def chat_reply() -> dict[str, Any]:
    return {
        "id": "chatcmpl_synthetic",
        "object": "chat.completion",
        "created": 0,
        "model": "synthetic-model",
        "service_tier": "flex",
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "done"}}],
    }


@pytest.fixture
def queue(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(flex_queue.random, "uniform", lambda low, _high: low)
    records: list[dict[str, Any]] = []

    async def run(
        steps: dict[str, list[Any]],
        *,
        on_call_finished: Any = None,
        api_key: Any = "synthetic-key",
        base_url: str = "https://api.openai.com/v1",
        **options: Any,
    ) -> Any:
        async def respond(request: httpx2.Request) -> httpx2.Response:
            body = json.loads(request.content)
            records.append(body)
            assert body["model"] == "synthetic-model"
            assert body["service_tier"] == "flex"
            assert body["store"] is False
            assert "tools" not in body
            if options.get("api") == "chat":
                assert request.url.path == "/v1/chat/completions"
                (message,) = body["messages"]
                assert message["role"] == "user"
                sequence = steps[message["content"]]
            else:
                assert request.url.path == "/v1/responses"
                sequence = steps[body["input"]]
            step = sequence.pop(0) if len(sequence) > 1 else sequence[0]
            if isinstance(step, Exception):
                raise step
            if callable(step):
                return await step()
            return step

        async with AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            on_call_finished=on_call_finished,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(respond), trust_env=False),
        ) as client:
            return await flex_queue.run_flex(client, "synthetic-model", list(steps), **options)

    return run, records


@pytest.mark.asyncio
@pytest.mark.parametrize(("budget", "veto"), [(60, False), (305, False), (305, True)])
async def test_chat_flex_waits_only_for_the_rejected_job(
    queue: Any, monkeypatch: pytest.MonkeyPatch, budget: int, veto: bool
) -> None:
    run, records = queue
    loop = asyncio.get_running_loop()
    now = start = loop.time()

    async def sleep(delay: float) -> None:
        nonlocal now
        now += delay

    async def ready() -> httpx2.Response:
        assert now == start
        return httpx2.Response(200, json=chat_reply())

    async def recovered() -> httpx2.Response:
        assert 300 < now - start < budget
        return httpx2.Response(200, json=chat_reply())

    monkeypatch.setattr(loop, "time", lambda: now)
    monkeypatch.setattr(flex_queue.asyncio, "sleep", sleep)
    monkeypatch.setattr(flex_queue.random, "uniform", lambda low, high: (low + high) / 2)
    denial = error(**{"retry-after-ms": "300000", "retry-after": "300"})
    if veto:
        denial.headers["x-should-retry"] = "false"
    waiting, peer = await run({"a": [denial, recovered], "b": [ready]}, api="chat", budget_seconds=budget)
    assert (peer.state, peer.attempts) == ("completed", 1)
    assert peer.chat_completion.choices[0].message.content == "done"
    if budget == 60 or veto:
        assert waiting.state == ("failed" if veto else "deferred")
        assert waiting.attempts == 1 and len(records) == 2
        assert waiting.error.code == "flex_unavailable"
    else:
        assert (waiting.state, waiting.attempts, len(records)) == ("completed", 2, 3)
        assert waiting.chat_completion.choices[0].message.content == "done" and waiting.response is None
        assert records[0] == records[2]


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["flex_unavailable", "organization_usage_limit_exceeded"])
async def test_chat_denial_with_choices_needs_reconciliation(queue: Any, code: str) -> None:
    run, records = queue
    directive = "true" if code == "flex_unavailable" else "false"
    body = {**error(code=code).json(), "choices": chat_reply()["choices"]}
    denial = httpx2.Response(429, headers={"x-should-retry": directive}, json=body)
    first, peer = await run({"a": [denial], "b": [httpx2.Response(200, json=chat_reply())]}, api="chat")
    assert first.state == "unknown" and first.error.response.json() == body
    assert peer.state == "completed" and len(records) == 2


@pytest.mark.asyncio
async def test_chat_keeps_conflicting_success_for_reconciliation(queue: Any) -> None:
    run, records = queue
    body = {**chat_reply(), **error().json()}
    [job] = await run({"a": [httpx2.Response(200, json=body)]}, api="chat")
    assert job.state == "unknown" and len(records) == 1
    assert job.chat_completion.choices[0].message.content == "done"


@pytest.mark.asyncio
@pytest.mark.parametrize("same_project", [True, False])
async def test_chat_cap_pauses_only_matching_peers(queue: Any, same_project: bool) -> None:
    run, records = queue
    denial = error(code="organization_usage_limit_exceeded", **{"x-should-retry": "false"})
    if not same_project:
        denial.headers["openai-project"] = "other-project"
    first, peer = await run({"a": [denial], "b": [httpx2.Response(200, json=chat_reply())]}, api="chat")
    if same_project:
        assert first.state == peer.state == "paused" and len(records) == 1
    else:
        assert (first.state, peer.state, len(records)) == ("failed", "completed", 2)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reason", "message", "state"),
    [
        ("stop", {"refusal": "Synthetic refusal"}, "completed"),
        ("length", {"content": "partial"}, "failed"),
        ("content_filter", {}, "failed"),
        (None, {"content": "partial"}, "unknown"),
        ("stop", {"content": ["invalid"]}, "unknown"),
    ],
)
async def test_chat_keeps_terminal_or_partial_work(
    queue: Any, reason: str | None, message: dict[str, Any], state: str
) -> None:
    run, records = queue
    body = chat_reply()
    body["choices"][0].update(finish_reason=reason, message={"role": "assistant", **message})
    [job] = await run({"a": [httpx2.Response(200, json=body)]}, api="chat")
    assert (job.state, job.attempts, len(records)) == (state, 1, 1)
    assert job.chat_completion.id == body["id"] and body["id"] not in repr(job)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "code", "kind"),
    [(429, "flex_unavailable", "resource_unavailable"), (503, "server_is_overloaded", "service_unavailable_error")],
)
async def test_ready_work_and_delayed_retry(queue: Any, status: int, code: str, kind: str) -> None:
    run, records = queue
    denial = httpx2.Response(
        status,
        headers={"retry-after-ms": "1"},
        json={"error": {"code": code, "type": kind, "message": "Synthetic"}, "usage": None},
    )
    results = await run({"a": [denial, success()], "b": [success()]})
    assert [r.state for r in results] == ["completed", "completed"]
    assert [r.attempts for r in results] == [2, 1]
    assert [r["input"] for r in records] == ["a", "b", "a"]


@pytest.mark.asyncio
async def test_attempt_budget(queue: Any) -> None:
    run, records = queue
    [result] = await run({"a": [error(503, "server_is_overloaded", **{"retry-after-ms": "0"})]}, max_attempts=2)
    assert (result.state, result.attempts, len(records)) == ("deferred", 2, 2)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "code", "directive"),
    [(429, "flex_unavailable", "invalid"), (503, "server_is_overloaded", "")],
)
async def test_unrecognized_directive_keeps_safe_capacity_retry(
    queue: Any, status: int, code: str, directive: str
) -> None:
    run, records = queue
    headers = {"x-should-retry": directive}
    denial = error(status, code, **headers)
    mixed = httpx2.Response(status, headers=headers, json={**denial.json(), "id": "resp_synthetic"})
    recovered, uncertain = await run({"a": [denial, success()], "b": [mixed, success()]}, max_attempts=2)
    assert (recovered.state, recovered.attempts) == ("completed", 2)
    assert (uncertain.state, uncertain.attempts) == ("unknown", 1)
    assert [r["input"] for r in records] == ["a", "b", "a"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "denial",
    [
        error(**{"retry-after": "900"}),
        error(**{"retry-after": "9" * 400}),
        error(503, "server_is_overloaded", **{"retry-after-ms": "1e999", "retry-after": "0"}),
    ],
)
async def test_delay_beyond_budget_defers_only_the_rejected_job(queue: Any, denial: httpx2.Response) -> None:
    run, records = queue
    waiting, ready = await run({"a": [denial, success()], "b": [success()]}, budget_seconds=1)
    assert (waiting.state, waiting.attempts, ready.state) == ("deferred", 1, "completed")
    assert isinstance(waiting.error, APIStatusError)
    assert waiting.error.status_code == denial.status_code
    assert [record["input"] for record in records] == ["a", "b"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "retry_after",
    [
        "Tue, 01 Dec 2026 00:02:00 GMT",
        "Tuesday, 01-Dec-26 00:02:00 GMT",
        "Tue Dec  1 00:02:00 2026",
        " \tTue Dec 01 00:02:00 2026\t ",
    ],
)
async def test_date_beyond_budget_preserves_error(
    queue: Any, monkeypatch: pytest.MonkeyPatch, retry_after: str
) -> None:
    run, records = queue
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(flex_queue, "datetime", SimpleNamespace(now=lambda _zone: now))
    denial = error(**{"retry-after-ms": "-1", "retry-after": retry_after, "x-request-id": "req_capacity"})
    [result] = await run({"a": [denial, success()]}, budget_seconds=1)
    assert (result.state, result.attempts, len(records)) == ("deferred", 1, 1)
    assert (result.error.status_code, result.error.code, result.error.request_id) == (
        429,
        "flex_unavailable",
        "req_capacity",
    )


@pytest.mark.asyncio
async def test_billing_pauses_exhausted_jobs_but_keeps_settled_results(queue: Any) -> None:
    run, records = queue
    results = await run(
        {
            "completed": [success()],
            "failed": [success("incomplete")],
            "unknown": [httpx2.ReadError("Synthetic disconnect")],
            "exhausted": [error()],
            "denied": [error(code="credit_balance_exhausted", **{"x-should-retry": "false"})],
            "unsent": [success()],
        },
        max_attempts=1,
        verified_funding=True,
    )
    assert [(r.state, r.attempts) for r in results] == [
        ("completed", 1),
        ("failed", 1),
        ("unknown", 1),
        ("paused", 1),
        ("paused", 1),
        ("paused", 0),
    ]
    assert isinstance(results[3].error, APIStatusError)
    assert results[3].error.code == "flex_unavailable"
    assert len(records) == 5


@pytest.mark.asyncio
async def test_billing_stops_only_this_queue(queue: Any) -> None:
    run, records = queue
    results = await run(
        {
            "a": [error(**{"retry-after": "900"})],
            "b": [error(code="credit_balance_exhausted", **{"x-should-retry": "false"})],
            "c": [success()],
        },
        verified_funding=True,
    )
    assert [(r.state, r.attempts) for r in results] == [("paused", 1), ("paused", 1), ("paused", 0)]
    assert len(records) == 2
    [result] = await run({"separate": [success()]})
    assert result.state == "completed"


@pytest.mark.asyncio
@pytest.mark.parametrize("code", ["credit_balance_exhausted", "billing_not_active"])
async def test_only_share_a_funding_stop_after_verification(queue: Any, code: str) -> None:
    run, records = queue
    jobs = {"a": [error(code=code, **{"x-should-retry": "false"})], "b": [success()]}
    first, other = await run(jobs)
    assert first.state == "failed" and isinstance(first.error, APIStatusError)
    assert other.state == "completed" and other.response.id == "resp_synthetic"
    first, other = await run(jobs, verified_funding=True)
    assert first.state == other.state == "paused" and other.attempts == 0
    assert [r["input"] for r in records] == ["a", "b", "a"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("name", "projects", "funding", "code", "paused"),
    [
        ("Team", ["proj"], True, "credit_balance_exhausted", True),
        ("Team", ["proj"], False, "credit_balance_exhausted", False),
        ("Team", ["proj"], False, "project_spend_limit_exceeded", True),
        (None, ["proj"], True, "credit_balance_exhausted", False),
        ("Team", [], True, "credit_balance_exhausted", False),
        ("Team", ["other"], True, "credit_balance_exhausted", False),
        ("Team", ["proj", "proj"], True, "credit_balance_exhausted", False),
    ],
)
async def test_billing_stop_with_an_organization_name_needs_the_exact_project(
    queue: Any,
    monkeypatch: pytest.MonkeyPatch,
    name: str | None,
    projects: list[str],
    funding: bool,
    code: str,
    paused: bool,
) -> None:
    run, records = queue
    monkeypatch.setenv("OPENAI_ORG_ID", "org")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "proj")
    headers = [("x-should-retry", "false"), ("openai-organization", "Team")]
    headers.extend(("openai-project", project) for project in projects)
    denial = httpx2.Response(429, headers=headers, json=error(code=code).json())
    first, peer = await run(
        {"a": [denial], "b": [success()]}, verified_funding=funding, verified_organization_name=name
    )
    assert isinstance(first.error, APIStatusError) and first.error.code == code
    if paused:
        assert first.state == peer.state == "paused" and peer.attempts == 0
        assert [r["input"] for r in records] == ["a"]
    else:
        assert first.state == "failed" and peer.response.id == "resp_synthetic"
        assert [r["input"] for r in records] == ["a", "b"]


@pytest.mark.asyncio
@pytest.mark.parametrize("conflict", ["id", "output", "usage", "type"])
async def test_mixed_billing_reply_needs_reconciliation(queue: Any, conflict: str) -> None:
    run, records = queue
    body = error(code="credit_balance_exhausted").json()
    if conflict == "type":
        body["error"]["type"] = "resource_unavailable"
    else:
        body[conflict] = {"id": "resp_synthetic", "output": [], "usage": {}}[conflict]
    denial = httpx2.Response(429, headers={"x-should-retry": "false"}, json=body)
    first, other = await run({"a": [denial], "b": [success()]}, verified_funding=True)
    assert first.state == "unknown" and first.attempts == 1
    assert isinstance(first.error, APIStatusError) and first.error.response.json() == body
    assert other.state == "completed" and other.response.id == "resp_synthetic"
    assert [r["input"] for r in records] == ["a", "b"]


@pytest.mark.asyncio
@pytest.mark.parametrize("source", ["fixed", "supplier", "lookup error", "other endpoint", "wrong project"])
async def test_share_key_stop_only_on_the_same_route_and_credential(queue: Any, source: str) -> None:
    run, records = queue
    stop = error(code="api_key_spend_limit_exceeded", **{"x-should-retry": "false"})
    keys = iter(["synthetic-capped", "synthetic-funded"])

    async def key() -> str:
        value = next(keys)
        if source == "lookup error" and value == "synthetic-capped":
            stop.request = httpx2.Request("POST", "https://synthetic.invalid/credentials")
            raise APIStatusError("Synthetic lookup failed", response=stop, body=stop.json()["error"])
        return value

    options: dict[str, Any] = {}
    if source in ("supplier", "lookup error"):
        options.update(api_key=key, verified_funding=True)
    elif source == "other endpoint":
        options["base_url"] = "https://synthetic.invalid/v1"
    elif source == "wrong project":
        stop.headers["openai-project"] = "different-project"
    first, other = await run({"a": [stop], "b": [success()]}, **options)
    assert isinstance(first.error, APIStatusError) and first.error.code == "api_key_spend_limit_exceeded"
    if source == "fixed":
        assert first.state == other.state == "paused" and other.attempts == 0
        assert [r["input"] for r in records] == ["a"]
    else:
        assert first.state == "failed" and other.state == "completed"
        assert other.response.id == "resp_synthetic"
        assert [r["input"] for r in records] == (["b"] if source == "lookup error" else ["a", "b"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [
        error(**{"x-should-retry": "false", "retry-after": "0"}),
        error(**{"x-should-retry": " FALSE "}),
        error(**{"x-should-retry": "true, false"}),
        error(**{"x-should-retry": "false", "retry-after-ms": "-1", "retry-after": "Tue Dec  1 00:02:00 2026"}),
        error(code="rate_limit_exceeded"),
        error(503, "unknown"),
        error(code="credit_balance_exhausted"),
        error(code="credit_balance_exhausted", **{"x-should-retry": "invalid"}),
        success("incomplete"),
        httpx2.Response(200, json={**success().json(), "error": {"code": "server_error", "message": "Synthetic"}}),
        httpx2.Response(200, json={**success().json(), "incomplete_details": {"reason": "max_output_tokens"}}),
        httpx2.Response(
            429,
            headers=[("x-should-retry", "true"), ("x-should-retry", "false")],
            json={"error": {"code": "flex_unavailable", "message": "Synthetic"}},
        ),
    ],
)
async def test_no_replay_without_known_capacity(queue: Any, response: httpx2.Response) -> None:
    run, records = queue
    [result] = await run({"a": [response]})
    assert (result.state, result.attempts, len(records)) == ("failed", 1, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "code"), [(429, "flex_unavailable"), (503, "server_is_overloaded")])
@pytest.mark.parametrize(
    ("kind", "fields"),
    [
        ("resource_unavailable", {"id": "resp_synthetic"}),
        ("resource_unavailable", {"output": [{"type": "message"}]}),
        ("resource_unavailable", {"usage": {"input_tokens": 1}}),
        ("insufficient_quota", {}),
    ],
)
async def test_ambiguous_capacity_reply_keeps_original_error(
    queue: Any, status: int, code: str, kind: str, fields: dict[str, Any]
) -> None:
    run, records = queue
    payload = {"error": {"code": code, "type": kind, "message": "Synthetic"}, **fields}
    denial = httpx2.Response(
        status, json=payload, headers={"x-request-id": "req_synthetic", "x-should-retry": "true", "retry-after": "0"}
    )
    uncertain, other = await run({"a": [denial, success()], "b": [success()]})
    assert (uncertain.state, uncertain.attempts) == ("unknown", 1)
    assert isinstance(uncertain.error, APIStatusError)
    assert uncertain.error.request_id == "req_synthetic"
    assert uncertain.error.response.json() == payload
    assert other.state == "completed"
    assert [r["input"] for r in records] == ["a", "b"]


@pytest.mark.asyncio
async def test_uncertain_disconnect(queue: Any) -> None:
    run, records = queue
    [result] = await run({"a": [httpx2.ReadError("Synthetic disconnect")]})
    assert (result.state, result.attempts, len(records)) == ("unknown", 1, 1)
    assert isinstance(result.error, APIConnectionError)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reply", "response_id"),
    [
        (httpx2.Response(200, content=b"{", headers={"content-type": "application/json"}), None),
        (httpx2.Response(200, content=b"\xff", headers={"content-type": "application/json"}), None),
        (httpx2.Response(200, content=b"null", headers={"content-type": "application/json"}), None),
        (httpx2.Response(200, text="Unexpected reply"), None),
        (httpx2.Response(200, json={"id": "resp_partial"}), "resp_partial"),
    ],
)
async def test_uncertain_reply_does_not_interrupt_capacity_recovery(
    queue: Any, reply: httpx2.Response, response_id: str | None
) -> None:
    run, records = queue
    results = await run(
        {
            "a": [success()],
            "b": [error(**{"retry-after": "0"}), reply],
            "c": [error(503, "server_is_overloaded", **{"retry-after": "0"}), success()],
        }
    )
    assert [(r.state, r.attempts) for r in results] == [("completed", 1), ("unknown", 2), ("completed", 2)]
    assert [r["input"] for r in records] == ["a", "b", "c", "b", "c"]
    assert results[0].response.id == results[2].response.id == "resp_synthetic"
    assert (results[1].response.id if results[1].response is not None else None) == response_id


@pytest.mark.asyncio
@pytest.mark.parametrize("retry", [False, True])
async def test_deadline_before_dispatch(queue: Any, monkeypatch: pytest.MonkeyPatch, retry: bool) -> None:
    run, records = queue
    loop = asyncio.get_running_loop()
    now = loop.time()
    create_task = loop.create_task

    def schedule(coro: Any, **kwargs: Any) -> asyncio.Task[Any]:
        nonlocal now
        task = create_task(coro, **kwargs)
        # Expire the budget after scheduling the next send, before the task runs.
        if records:
            now += 1
        return task

    monkeypatch.setattr(loop, "time", lambda: now)
    monkeypatch.setattr(loop, "create_task", schedule)
    steps = {"a": [error(**{"retry-after": "0"}), success()]} if retry else {"a": [success()], "b": [success()]}
    results = await run(steps, budget_seconds=1)
    assert [r["input"] for r in records] == ["a"]
    if retry:
        [result] = results
        assert (result.state, result.attempts) == ("deferred", 1)
        assert result.error.code == "flex_unavailable"
    else:
        assert [(r.state, r.attempts) for r in results] == [("completed", 1), ("deferred", 0)]
        assert results[0].response is not None
        assert results[1].error is None


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "state"), [("completed", "completed"), ("incomplete", "failed")])
async def test_reply_during_deadline_cleanup_replaces_timeout(queue: Any, status: str, state: str) -> None:
    run, records = queue
    observed: list[int | None] = []

    async def finished(event: CallFinishedEvent) -> None:
        observed.append(event.status_code)
        await asyncio.Event().wait()

    async def late_reply() -> httpx2.Response:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            return success(status)
        raise AssertionError("Only cancellation can wake this transport")

    settled, pending = await asyncio.wait_for(
        run({"a": [late_reply], "b": [success()]}, budget_seconds=0.2, on_call_finished=finished), timeout=2
    )
    assert observed == [200]
    assert settled.state == state
    assert settled.response is not None and settled.response.status == status
    assert settled.error is None
    assert (pending.state, pending.attempts) == ("deferred", 0)
    assert len(records) == 1


@pytest.mark.asyncio
async def test_deadline_and_cancellation(queue: Any) -> None:
    run, records = queue
    started, cancelled = asyncio.Event(), asyncio.Event()

    async def hold() -> httpx2.Response:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
        return success()

    results = await run({"a": [hold], "b": [success()]}, budget_seconds=0.2)
    assert [(r.state, r.attempts) for r in results] == [("unknown", 1), ("deferred", 0)]
    assert isinstance(results[0].error, asyncio.TimeoutError)
    assert cancelled.is_set()
    assert len(records) == 1
    started.clear()
    cancelled.clear()
    progress: list[flex_queue.Result] = []
    task = asyncio.create_task(run({"a": [success()], "b": [hold], "c": [success()]}, progress=progress))
    await asyncio.wait_for(started.wait(), 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert cancelled.is_set()
    assert [record["input"] for record in records[1:]] == ["a", "b"]
    assert [(r.state, r.attempts) for r in progress] == [("completed", 1), ("unknown", 1), ("deferred", 0)]
    assert progress[0].response is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reply", "state", "code"),
    [
        (success(), "completed", None),
        (
            httpx2.Response(200, json={**success().json(), "error": {"code": "server_error", "message": "Synthetic"}}),
            "failed",
            None,
        ),
        (error(code="credit_balance_exhausted", **{"x-should-retry": "false"}), "paused", "credit_balance_exhausted"),
        (error(**{"retry-after": "10"}), "deferred", "flex_unavailable"),
    ],
)
async def test_cancel_after_reply_keeps_result_and_billing_pause(
    queue: Any, reply: httpx2.Response, state: str, code: str | None
) -> None:
    run, records = queue
    progress: list[flex_queue.Result] = []

    def finished(_event: Any) -> None:
        if len(records) == 2:
            # Cancel the waiting queue once the SDK send has settled.
            sending = asyncio.current_task()
            assert sending is not None
            sending.add_done_callback(lambda _: runner.cancel())

    runner = asyncio.create_task(
        run(
            {"a": [success()], "b": [reply], "c": [success()]},
            progress=progress,
            on_call_finished=finished,
            verified_funding=True,
        )
    )
    with pytest.raises(asyncio.CancelledError):
        await runner
    assert [r["input"] for r in records] == ["a", "b"]
    assert [(r.state, r.attempts) for r in progress] == [
        ("completed", 1),
        (state, 1),
        ("paused" if state == "paused" else "deferred", 0),
    ]
    if code is None:
        assert progress[1].response is not None and progress[1].response.id == "resp_synthetic"
    else:
        assert isinstance(progress[1].error, APIStatusError) and progress[1].error.code == code


@pytest.mark.asyncio
@pytest.mark.parametrize("observer", ["cancel", "deadline", "error"])
@pytest.mark.parametrize("billing", [False, True])
async def test_record_reply_before_async_observer(queue: Any, observer: str, billing: bool) -> None:
    run, records = queue
    progress: list[flex_queue.Result] = []
    observed: list[int | None] = []

    async def finished(event: CallFinishedEvent) -> None:
        observed.append(event.status_code)
        if observer == "error":
            raise RuntimeError("Synthetic observer failure")
        if observer == "cancel":
            runner.cancel()
        await asyncio.Event().wait()

    reply = error(code="credit_balance_exhausted", **{"x-should-retry": "false"}) if billing else success()
    budget = 0.2 if observer == "deadline" else 60
    runner = asyncio.create_task(
        run(
            {"a": [reply], "b": [success()]},
            progress=progress,
            on_call_finished=finished,
            budget_seconds=budget,
            verified_funding=True,
        )
    )
    if observer == "cancel":
        with pytest.raises(asyncio.CancelledError):
            await runner
    else:
        await asyncio.wait_for(runner, 2)

    first, second = progress
    if billing:
        assert first.state == "paused" and isinstance(first.error, APIStatusError)
        assert first.error.code == "credit_balance_exhausted"
        assert (second.state, second.attempts) == ("paused", 0)
    else:
        assert first.state == "completed" and first.error is None
        assert first.response is not None and first.response.id == "resp_synthetic"
        assert (second.state, second.attempts) == (("completed", 1) if observer == "error" else ("deferred", 0))
    assert observed == ([429] if billing else [200] * (1 + second.attempts))
    assert first.attempts == 1 and len(records) == len(observed)


@pytest.mark.asyncio
async def test_progress_cannot_mix_runs(queue: Any) -> None:
    run, records = queue
    progress: list[flex_queue.Result] = []
    assert await run({"a": [success()]}, progress=progress) is progress
    with pytest.raises(ValueError, match="empty progress"):
        await run({"b": [success()]}, progress=progress)
    assert progress[0].state == "completed"
    assert len(records) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("options", [{"max_attempts": 0}, {"budget_seconds": 0}, {"budget_seconds": float("nan")}])
async def test_invalid_budget_does_not_send(queue: Any, options: dict[str, Any]) -> None:
    run, records = queue
    with pytest.raises(ValueError):
        await run({"a": [success()]}, **options)
    assert not records


def test_delay_headers_and_jitter(monkeypatch: pytest.MonkeyPatch) -> None:
    from openai import RateLimitError

    monkeypatch.setattr(flex_queue.random, "uniform", lambda _low, high: high)
    for headers, expected in [
        ({"retry-after-ms": "100"}, 0.15),
        ({"retry-after": "2"}, 2.05),
        ({"retry-after": "nan"}, 0.5),
        ({"retry-after": " +Infinity "}, 0.5),
        ({"retry-after-ms": "inf", "retry-after": "2"}, 2.05),
        ({"retry-after-ms": "-1", "retry-after": "1e9_99"}, 0.5),
        ({"retry-after": "-1"}, 0.5),
    ]:
        response = error(**headers)
        response.request = httpx2.Request("POST", "https://synthetic.invalid/v1/responses")
        failure = RateLimitError("Synthetic", response=response, body={})
        assert flex_queue.delay(failure, 1) == pytest.approx(expected)


def test_http_date_hint_and_capped_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    from openai import RateLimitError

    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    monkeypatch.setattr(flex_queue, "datetime", SimpleNamespace(now=lambda _zone: now))
    intervals: list[tuple[float, float]] = []

    def upper(low: float, high: float) -> float:
        intervals.append((low, high))
        return high

    monkeypatch.setattr(flex_queue.random, "uniform", upper)
    for headers, expected in [
        ({"retry-after": "Tue, 15 Dec 2026 00:00:30 GMT"}, 30.05),
        ({"retry-after-ms": "invalid", "retry-after": "Tue, 15 Dec 2026 00:00:30 GMT"}, 30.05),
        ({"retry-after": "Tue Dec 15 00:00:30 2026"}, 30.05),
        ({"retry-after-ms": "0", "retry-after": "Tue Dec 15 00:00:30 2026"}, 0.05),
        ({"retry-after": "invalid"}, 8),
        ({"retry-after": "Tue, 15 Dec 2026 00:00:30"}, 8),
        ({"retry-after": "Wed Dec 15 00:00:30 2026"}, 8),
        ({"retry-after": "Tue Dec 15 00:00:30 2026 extra"}, 8),
        ({"retry-after": "Tue Dec 15 00:00:30 2026\f"}, 8),
        ({"retry-after": "Wed Dec  1 00:02:00 123"}, 8),
    ]:
        response = error(**headers)
        response.request = httpx2.Request("POST", "https://synthetic.invalid/v1/responses")
        failure = RateLimitError("Synthetic", response=response, body={})
        assert flex_queue.delay(failure, 100) == pytest.approx(expected)
    assert intervals == [(0, 0.05)] * 4 + [(4, 8)] * 6
