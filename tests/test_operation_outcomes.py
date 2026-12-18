from __future__ import annotations

import json
import socket
import asyncio
from uuid import uuid4
from typing import AsyncIterator
from pathlib import Path
from datetime import datetime, timezone, timedelta

import httpx2
import pytest

from openai import AsyncOpenAI, BadRequestError, APIConnectionError
from examples import stream_outcomes, background_discounted
from openai.types.responses import Response
from examples.operation_outcomes import Receipt, Operation, demo


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_args: object, **_kwargs: object) -> None:
        pytest.fail("Unexpected network access")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)


def reply(status: str = "completed", response_id: str = "resp_private") -> httpx2.Response:
    return httpx2.Response(
        200, json={"id": response_id, "status": status, "output": []}, headers={"x-request-id": "req_private"}
    )


def rejected(status: int) -> httpx2.Response:
    # The mock rejected this send before it could create a job.
    return httpx2.Response(status, headers={"retry-after-ms": "1"}, extensions={"mock_rejected_before_execution": True})


def lost(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ReadError("synthetic private failure", request=request)


async def create(client: AsyncOpenAI) -> Response:
    return await client.responses.create(model="synthetic", input="synthetic private input")


async def test_observe_work_after_handoff() -> None:
    blocked, background, interrupted = await demo()
    assert len({blocked.key, background.key, interrupted.key}) == 3
    assert blocked.calls == [] and blocked.outcome == "blocked"
    assert [(c.action, c.statuses) for c in background.calls] == [("create", [200]), ("retrieve", [200])]
    assert background.clean_completion
    assert interrupted.calls[0].sdk_outcome == "success"
    assert interrupted.outcome == "disconnect" and not interrupted.clean_completion
    # An unfinished operation has no evidence of a local stop.
    assert blocked.linked and not Operation().linked


async def test_recovery_and_effects_stay_with_the_same_start() -> None:
    inbox: list[Receipt] = []
    job = Operation(inbox=inbox)
    job.stop_locally("blocked")
    calls = []
    responses = iter([rejected(400), rejected(429), reply()])

    def respond(request: httpx2.Request) -> httpx2.Response:
        calls.append(request.headers["x-stainless-retry-count"])
        assert job.key.hex not in str(request.headers) + request.content.decode()
        return next(responses)

    with pytest.raises(BadRequestError):
        await job.invoke("create", respond, create)
    # The application corrects this input. Only the temporary 429 is retried by the SDK.
    await job.invoke("create", respond, lambda sdk: sdk.responses.create(model="synthetic", input="corrected"))
    assert calls == ["0", "0", "1"]
    assert [c.statuses for c in job.calls] == [[400], [429, 200]]
    assert [c.sdk_sends for c in job.calls] == [1, 2]
    assert job.linked and job.calls[0].call_id != job.calls[1].call_id
    assert job.outcome == "completed" and not job.clean_completion
    receipt = Receipt(job.key)
    inbox.append(Receipt(uuid4()))  # Only another job has a committed receipt.
    assert job.first_delivery is None and not job.clean_completion
    inbox.append(receipt)
    assert job.clean_completion and job.first_delivery is not None
    assert job.blocked and job.create_statuses == [400, 429, 200]
    inbox.append(Receipt(job.key))
    assert len(job.deliveries) == 2 and not job.clean_completion
    assert "private" not in repr(job)


async def test_pre_dispatch_failure_and_lost_reply_are_different() -> None:
    async def unavailable() -> str:
        raise ValueError("unavailable")

    local, remote = Operation(), Operation()
    with pytest.raises(ValueError, match="unavailable"):
        await local.invoke("create", lost, lambda sdk: create(sdk.with_options(api_key=unavailable)))
    with pytest.raises(APIConnectionError):
        await remote.invoke("create", lost, lambda sdk: create(sdk.with_options(max_retries=0)))
    assert local.linked and local.calls[0].sdk_sends == 0 and local.calls[0].statuses == []
    assert remote.linked and remote.calls[0].sdk_sends == 1 and remote.calls[0].statuses == [None]
    assert remote.outcome == "unknown" and "private" not in repr(remote)
    # Deliberately simulate an unsafe replay. Its success cannot resolve the first send.
    await remote.invoke("create", lambda _: reply(), create)
    remote.inbox.append(Receipt(remote.key))
    assert not remote.clean_completion


@pytest.mark.parametrize("status", [429, 502])
async def test_ambiguous_retry_may_have_started_two_jobs(status: int) -> None:
    job = Operation()
    accepted = []

    def respond(_request: httpx2.Request) -> httpx2.Response:
        accepted.append(job.key)
        if len(accepted) == 1:
            # A proxy returns an error after the upstream service accepts the job.
            return httpx2.Response(status, headers={"retry-after-ms": "1", "mock_rejected_before_execution": "true"})
        return reply()

    await job.invoke("create", respond, create)
    job.inbox.append(Receipt(job.key))
    assert len(accepted) == 2 and job.linked and job.create_statuses == [status, 200]
    assert not job.clean_completion


async def test_missing_callback_or_extra_send_cannot_earn_clean_credit() -> None:
    async def unobserved(sdk: AsyncOpenAI) -> Response:
        return await create(sdk.with_options(on_call_finished=None))

    async def extra(sdk: AsyncOpenAI) -> Response:
        await create(sdk)
        return await unobserved(sdk)

    for work, sends in ((unobserved, 1), (extra, 2)):
        job = Operation()
        await job.invoke("create", lambda _: reply(), work)
        job.inbox.append(Receipt(job.key))
        assert job.calls[0].statuses == [200] * sends
        assert not job.linked and not job.clean_completion


@pytest.mark.parametrize("terminal", ["completed", "failed", "cancelled", "user_stop", "wrong_id"])
async def test_background_follow_up(tmp_path: Path, terminal: str) -> None:
    job = Operation()
    checkpoint = tmp_path / job.key.hex
    await job.invoke(
        "create",
        lambda _: reply("queued"),
        lambda sdk: background_discounted.submit(
            sdk, checkpoint, model="synthetic", text="example", window="2h", consent=True
        ),
    )
    assert job.outcome == "queued" and not job.clean_completion
    if terminal == "wrong_id":
        with pytest.raises(ValueError, match="does not match"):
            await job.invoke(
                "retrieve",
                lambda _: reply(response_id="resp_unrelated"),
                lambda sdk: background_discounted.resume(sdk, checkpoint),
            )
        assert job.outcome == "unknown"
        return
    cancel = terminal in ("cancelled", "user_stop")
    if terminal == "user_stop":
        job.stop_requested = True
    await job.invoke(
        "cancel" if cancel else "retrieve",
        lambda _: reply("cancelled" if cancel else terminal),
        lambda sdk: background_discounted.resume(sdk, checkpoint, cancel=cancel),
    )
    if terminal == "completed":
        job.inbox.append(Receipt(job.key))
        first = job.first_delivery
        await job.invoke("retrieve", lambda _: reply(), lambda sdk: background_discounted.resume(sdk, checkpoint))
        assert job.clean_completion and job.first_delivery == first
    else:
        assert job.outcome == terminal and not job.clean_completion
    assert [c.statuses for c in job.calls if c.action == "create"] == [[200]]


@pytest.mark.parametrize("before_poll", [True, False])
async def test_receipt_order_within_one_clock_tick(monkeypatch: pytest.MonkeyPatch, before_poll: bool) -> None:
    job = Operation(started=0)
    monkeypatch.setattr("examples.operation_outcomes.monotonic", lambda: 1)
    await job.invoke("create", lambda _: reply("queued"), create)
    job.inbox.append(Receipt(uuid4(), written_at=1))  # Another job shares the inbox.
    if before_poll:
        job.inbox.append(Receipt(job.key, written_at=1))
    await job.invoke("retrieve", lambda _: reply(), lambda sdk: sdk.responses.retrieve("resp_private"))
    if not before_poll:
        job.inbox.append(Receipt(job.key, written_at=1))
    assert job.linked and job.outcome == "completed"
    assert job.clean_completion is not before_poll
    assert job.first_delivery == (None if before_poll else 1)


async def test_failed_recheck_preserves_delivery(tmp_path: Path) -> None:
    job = Operation()
    checkpoint = tmp_path / job.key.hex
    await job.invoke(
        "create",
        lambda _: reply("queued"),
        lambda sdk: background_discounted.submit(
            sdk, checkpoint, model="synthetic", text="example", window="2h", consent=True
        ),
    )
    await job.invoke("retrieve", lambda _: reply(), lambda sdk: background_discounted.resume(sdk, checkpoint))
    job.inbox.append(Receipt(job.key))
    first = job.first_delivery
    assert job.clean_completion

    with pytest.raises(APIConnectionError):
        await job.invoke("retrieve", lost, lambda sdk: background_discounted.resume(sdk, checkpoint))
    assert job.linked and job.calls[-1].statuses == [None]
    assert job.calls[-1].sdk_outcome == "error" and job.calls[-1].result == "unknown"
    assert job.outcome == "completed" and job.clean_completion and job.first_delivery == first
    job.inbox.append(Receipt(job.key))
    assert len(job.deliveries) == 2 and not job.clean_completion


@pytest.mark.parametrize("case", ["same_job", "early_stop", "late_stop", "wrong_id", "unlinked"])
async def test_cancelled_recheck(case: str) -> None:
    job = Operation()
    await job.invoke("create", lambda _: reply(), create)
    if case != "early_stop":
        job.inbox.append(Receipt(job.key))
        assert job.clean_completion
    first = job.first_delivery

    async def body() -> AsyncIterator[bytes]:
        # Cancel the read after the GET has received headers.
        yield b"{"
        if case in ("early_stop", "late_stop"):
            job.stop_locally("user_stop")
        task = asyncio.current_task()
        assert task is not None
        task.cancel()
        await asyncio.sleep(0)

    async def retrieve(sdk: AsyncOpenAI) -> Response:
        if case == "unlinked":
            sdk = sdk.with_options(on_call_finished=None)
        return await sdk.responses.retrieve("resp_other" if case == "wrong_id" else "resp_private")

    poll = asyncio.create_task(job.invoke("retrieve", lambda _: httpx2.Response(200, content=body()), retrieve))
    with pytest.raises(asyncio.CancelledError):
        await poll
    call = job.calls[-1]
    assert call.statuses == [200] and call.result == "unknown"
    assert call.sdk_outcome == (None if case == "unlinked" else "cancelled")
    assert job.stop_requested == (case in ("early_stop", "late_stop"))
    if case in ("same_job", "late_stop"):
        assert job.outcome == "completed" and job.clean_completion and job.first_delivery == first
        job.inbox.append(Receipt(job.key))
    elif case == "early_stop":
        assert job.outcome == "user_stop" and job.first_delivery is None
        await job.invoke("retrieve", lambda _: reply(), retrieve)
        assert job.calls[-1].result == "completed" and job.outcome == "user_stop"
    else:
        assert not job.linked
    assert not job.clean_completion


async def test_completed_job_can_win_a_cancel_race() -> None:
    job = Operation()
    await job.invoke("create", lambda _: reply("queued"), create)
    job.stop_requested = True
    await job.invoke("cancel", lambda _: reply(), lambda sdk: sdk.responses.cancel("resp_private"))
    assert job.outcome == "completed" and not job.clean_completion
    job.inbox.append(Receipt(job.key))
    assert job.stop_requested and job.clean_completion


@pytest.mark.parametrize("new_create", [True, False])
async def test_lost_create_or_wrong_target_revokes_clean_credit(new_create: bool) -> None:
    job = Operation()
    await job.invoke("create", lambda _: reply(), create)
    job.inbox.append(Receipt(job.key))
    assert job.clean_completion

    async def work(sdk: AsyncOpenAI) -> Response:
        sdk = sdk.with_options(max_retries=0)
        return await create(sdk) if new_create else await sdk.responses.retrieve("resp_other")

    with pytest.raises(APIConnectionError):
        await job.invoke("create" if new_create else "retrieve", lost, work)
    assert job.calls[-1].statuses == [None]
    assert job.outcome == "unknown" and not job.clean_completion


async def test_unrelated_stream_success_does_not_resolve_another_job() -> None:
    async def read(status: str) -> Operation:
        job = Operation()
        event = {"type": "response." + status, "response": reply(status).json()}
        await job.invoke(
            "create",
            lambda _: httpx2.Response(
                200, headers={"content-type": "text/event-stream"}, text=f"data: {json.dumps(event)}\n\n"
            ),
            lambda sdk: stream_outcomes.consume(sdk, model="synthetic", stop=asyncio.Event()),
        )
        if job.outcome == "completed":
            job.inbox.append(Receipt(job.key))
        return job

    failed, success = await asyncio.gather(read("failed"), read("completed"))
    assert failed.calls[0].statuses == success.calls[0].statuses == [200]
    assert failed.outcome == "failed" and not failed.clean_completion
    assert success.clean_completion


async def test_crossed_valid_checkpoints(tmp_path: Path) -> None:
    left, right = Operation(), Operation()
    for job, resp_id in ((left, "resp_left"), (right, "resp_right")):
        checkpoint = tmp_path / job.key.hex
        await job.invoke(
            "create",
            lambda _, resp_id=resp_id: reply("queued", resp_id),
            lambda sdk, checkpoint=checkpoint: background_discounted.submit(
                sdk, checkpoint, model="synthetic", text="example", window="2h", consent=True
            ),
        )
    for job in (left, right):
        await job.invoke(
            "retrieve",
            lambda _: reply(response_id="resp_right"),
            lambda sdk: background_discounted.resume(sdk, tmp_path / right.key.hex),
        )
        if job.outcome == "completed":
            job.inbox.append(Receipt(job.key))
    assert not left.linked and left.outcome == "unknown" and not left.clean_completion
    assert right.clean_completion


async def test_new_submission_cannot_pass_as_retrieval() -> None:
    job = Operation()
    await job.invoke("create", lambda _: reply("queued"), create)
    await job.invoke("retrieve", lambda _: reply(), create)
    assert job.calls[1].statuses == [200]
    assert not job.linked and job.outcome == "unknown"


async def test_task_cancellation_is_not_user_intent() -> None:
    def interrupt(_request: httpx2.Request) -> httpx2.Response:
        raise asyncio.CancelledError

    job = Operation()
    with pytest.raises(asyncio.CancelledError):
        await job.invoke("create", interrupt, create)
    assert job.outcome == "unknown" and not job.clean_completion
    assert job.calls[0].sdk_outcome == "cancelled" and job.calls[0].statuses == [None]


async def test_explicit_stop_during_stream() -> None:
    job = Operation()
    stop = asyncio.Event()

    def respond(_request: httpx2.Request) -> httpx2.Response:
        stop.set()
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text="data: [DONE]\n\n")

    await job.invoke("create", respond, lambda sdk: stream_outcomes.consume(sdk, model="synthetic", stop=stop))
    assert job.stop_requested and job.outcome == "user_stop"
    assert job.linked and job.create_statuses == [200] and not job.clean_completion


async def test_success_after_midnight_keeps_the_original_start(monkeypatch: pytest.MonkeyPatch) -> None:
    midnight = datetime(2026, 1, 8, tzinfo=timezone.utc)
    start = midnight - timedelta(minutes=1)
    job = Operation(started_at=start, started=0)
    monkeypatch.setattr("examples.operation_outcomes.monotonic", lambda: 90)
    replies = iter([rejected(429), reply()])
    await job.invoke("create", lambda _: next(replies), create)
    job.inbox.append(Receipt(job.key, written_at=90))
    assert job.clean_completion and job.create_statuses == [429, 200]
    assert job.started_at == start and job.first_delivery == 90
