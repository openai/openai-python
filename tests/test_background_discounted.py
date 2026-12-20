from __future__ import annotations

import json
import asyncio
from typing import Any
from pathlib import Path

import anyio
import httpx2
import pytest

from openai import AsyncOpenAI, BadRequestError, CallFinishedEvent, APIConnectionError
from examples import background_discounted as example


def response(status: str) -> httpx2.Response:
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


@pytest.fixture
def harness(tmp_path: Path) -> Any:
    records: list[httpx2.Request] = []
    steps: list[Any] = []
    checkpoint = tmp_path / "job.json"

    async def respond(request: httpx2.Request) -> httpx2.Response:
        records.append(request)
        if request.method == "POST" and request.url.path == "/v1/responses":
            assert json.loads(checkpoint.read_text()) == {"response_id": None, "status": "submission_unknown"}
        step = steps.pop(0)
        if isinstance(step, Exception):
            raise step
        if callable(step):
            return await step()
        return step

    client = AsyncOpenAI(
        api_key="synthetic-key",
        base_url="https://synthetic.invalid/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(respond)),
    )
    return client, checkpoint, records, steps


@pytest.mark.asyncio
@pytest.mark.parametrize("window", ["2h", "8h"])
async def test_submit_persist_resume_and_duplicate(harness: Any, window: example.Window) -> None:
    client, checkpoint, records, steps = harness
    async with client:
        steps.extend([response("queued"), response("in_progress"), response("completed"), response("completed")])
        accepted = await example.submit(
            client, checkpoint, model="synthetic-model", text="Synthetic task", window=window, consent=True
        )
        assert example.describe(accepted).startswith("queued: pending")
        assert json.loads(checkpoint.read_text()) == {"response_id": "resp_synthetic", "status": "queued"}
        with pytest.raises(FileExistsError):
            await example.submit(
                client, checkpoint, model="synthetic-model", text="Synthetic task", window=window, consent=True
            )
        assert json.loads(records[0].content) == {
            "model": "synthetic-model",
            "input": "Synthetic task",
            "service_tier": "default",
            "background": True,
            "stream": False,
            "store": False,
            "background_options": {"completion_window": window},
        }
        assert example.describe(await example.resume(client, checkpoint)).startswith("in_progress: pending")
        assert example.describe(await example.resume(client, checkpoint)) == "completed: terminal success"
        # Repeated delivery/checking retrieves the same response and never submits.
        assert example.describe(await example.resume(client, checkpoint)) == "completed: terminal success"
        assert [(r.method, r.url.path) for r in records] == [
            ("POST", "/v1/responses"),
            *[("GET", "/v1/responses/resp_synthetic")] * 3,
        ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "details"),
    [
        ("failed", {"error": {"code": "server_error", "message": "Synthetic failure"}}),
        ("incomplete", {"incomplete_details": {"reason": "max_output_tokens"}}),
        ("cancelled", {}),
    ],
)
async def test_failure_after_acceptance_and_cancel(harness: Any, status: str, details: Any) -> None:
    client, checkpoint, records, steps = harness
    async with client:
        steps.extend([response("queued"), httpx2.Response(200, json={**response(status).json(), **details})])
        await example.submit(
            client, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
        )
        result = await example.resume(client, checkpoint, cancel=status == "cancelled")
        assert example.describe(result) == f"{status}: terminal without success"
        assert json.loads(checkpoint.read_text())["status"] == status
        assert len(records) == 2
        assert records[1].url.path == "/v1/responses/resp_synthetic" + ("/cancel" if status == "cancelled" else "")


@pytest.mark.asyncio
async def test_ambiguous_submit_never_replayed(harness: Any) -> None:
    client, checkpoint, records, steps = harness
    async with client:
        steps.append(httpx2.ReadError("Synthetic disconnect"))
        with pytest.raises(APIConnectionError):
            await example.submit(
                client, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
            )
        with pytest.raises(FileExistsError):
            await example.submit(
                client, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
            )
        with pytest.raises(ValueError, match="reconcile"):
            await example.resume(client, checkpoint)
        assert len(records) == 1


@pytest.mark.asyncio
async def test_unsupported_configuration_is_not_replaced(harness: Any) -> None:
    client, checkpoint, records, steps = harness
    events: list[CallFinishedEvent] = []

    def observe(event: CallFinishedEvent) -> None:
        events.append(event)
        raise RuntimeError("Synthetic observer failure")

    async with client:
        observed = client.with_options(on_call_finished=observe)
        steps.append(
            httpx2.Response(400, json={"error": {"code": "unsupported_value", "message": "Synthetic rejection"}})
        )
        with pytest.raises(BadRequestError):
            await example.submit(
                observed, checkpoint, model="synthetic-model", text="Synthetic task", window="8h", consent=True
            )
        assert [(event.outcome, event.status_code) for event in events] == [("error", 400)]
        assert len(records) == 1
        assert json.loads(checkpoint.read_text())["response_id"] is None


@pytest.mark.asyncio
@pytest.mark.parametrize("options", [{"window": "soonest", "consent": True}, {"window": "2h", "consent": False}])
async def test_invalid_selection_sends_nothing(harness: Any, options: Any) -> None:
    client, checkpoint, records, _steps = harness
    async with client:
        with pytest.raises(ValueError):
            await example.submit(client, checkpoint, model="synthetic-model", text="Synthetic task", **options)
        assert not records
        assert not checkpoint.exists()


@pytest.mark.asyncio
async def test_cancel_during_submit_keeps_unknown_marker(harness: Any) -> None:
    client, checkpoint, records, steps = harness
    started = asyncio.Event()

    async def hold() -> httpx2.Response:
        started.set()
        await asyncio.Event().wait()
        return response("queued")

    async with client:
        steps.append(hold)
        task = asyncio.create_task(
            example.submit(
                client, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
            )
        )
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert json.loads(checkpoint.read_text())["response_id"] is None
        assert len(records) == 1


@pytest.mark.asyncio
async def test_cancelled_send_still_notifies_observer(harness: Any) -> None:
    client, checkpoint, records, steps = harness
    events: list[CallFinishedEvent] = []

    async def cancel_request() -> None:
        scope.cancel()
        await anyio.sleep(0)

    async def observe(event: CallFinishedEvent) -> None:
        await anyio.sleep(0)
        events.append(event)

    async with client:
        observed = client.with_options(on_call_finished=observe)
        steps.append(cancel_request)
        with anyio.CancelScope() as scope:
            await example.submit(
                observed, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
            )
        assert scope.cancelled_caught
        assert [event.outcome for event in events] == ["cancelled"]
        assert json.loads(checkpoint.read_text())["response_id"] is None
        assert len(records) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("operation", "status"),
    [
        ("submit", "queued"),
        ("submit", "completed"),
        ("submit", "failed"),
        ("poll", "completed"),
        ("cancel", "cancelled"),
    ],
)
async def test_cancel_during_observer_keeps_reply(harness: Any, operation: str, status: str) -> None:
    client, checkpoint, records, steps = harness
    entered = asyncio.Event()
    events: list[CallFinishedEvent] = []

    async def observe(event: CallFinishedEvent) -> None:
        events.append(event)
        entered.set()
        await asyncio.Event().wait()

    async with client:
        observed = client.with_options(on_call_finished=observe)
        steps.append(response(status))
        if operation == "submit":
            call = example.submit(
                observed, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
            )
        else:
            checkpoint.write_text(json.dumps({"response_id": "resp_synthetic", "status": "queued"}))
            call = example.resume(observed, checkpoint, cancel=operation == "cancel")
        task = asyncio.create_task(call)
        await asyncio.wait_for(entered.wait(), 1)
        saved = json.loads(checkpoint.read_text())
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert saved == {"response_id": "resp_synthetic", "status": status}
        assert json.loads(checkpoint.read_text()) == saved
        assert [event.outcome for event in events] == ["success"]
        assert len(records) == 1


@pytest.mark.asyncio
async def test_observer_failure_preserves_checkpoint_error(harness: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    client, checkpoint, records, steps = harness
    order: list[str] = []

    def fail_write(_source: Path, _target: Path) -> None:
        order.append("write")
        raise OSError("Synthetic checkpoint failure")

    async def observe(event: CallFinishedEvent) -> None:
        order.append(event.outcome)
        raise RuntimeError("Synthetic observer failure")

    async with client:
        observed = client.with_options(on_call_finished=observe)
        monkeypatch.setattr(Path, "replace", fail_write)
        steps.append(response("queued"))
        with pytest.raises(OSError, match="checkpoint"):
            await example.submit(
                observed, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
            )
        assert order == ["write", "success"]
        assert json.loads(checkpoint.read_text()) == {"response_id": None, "status": "submission_unknown"}
        assert len(records) == 1


@pytest.mark.asyncio
async def test_failed_resume_retains_id(harness: Any) -> None:
    client, checkpoint, records, steps = harness
    async with client:
        steps.extend([response("queued"), httpx2.ReadError("Synthetic disconnect"), response("completed")])
        await example.submit(
            client, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
        )
        with pytest.raises(APIConnectionError):
            await example.resume(client, checkpoint, cancel=True)
        assert json.loads(checkpoint.read_text())["response_id"] == "resp_synthetic"
        assert example.describe(await example.resume(client, checkpoint)) == "completed: terminal success"
        assert records[-1].method == "GET"


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel", [False, True])
async def test_wrong_response_cannot_replace_checkpoint(harness: Any, cancel: bool) -> None:
    client, checkpoint, records, steps = harness
    wrong = {**response("completed").json(), "id": "resp_other"}
    steps.extend([response("queued"), httpx2.Response(200, json=wrong), response("completed")])
    async with client:
        await example.submit(
            client, checkpoint, model="synthetic-model", text="Synthetic task", window="8h", consent=True
        )
        saved = checkpoint.read_bytes()
        with pytest.raises(ValueError, match="ID"):
            await example.resume(client, checkpoint, cancel=cancel)
        assert checkpoint.read_bytes() == saved
        assert example.describe(await example.resume(client, checkpoint)) == "completed: terminal success"
        assert records[-1].url.path == "/v1/responses/resp_synthetic"


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_id", [None, "", {"content": "Synthetic"}])
async def test_missing_id_preserves_unknown_submission(harness: Any, invalid_id: Any) -> None:
    client, checkpoint, records, steps = harness
    steps.append(httpx2.Response(200, json={**response("completed").json(), "id": invalid_id}))
    async with client:
        with pytest.raises(ValueError, match="ID"):
            await example.submit(
                client, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
            )
        assert json.loads(checkpoint.read_text()) == {"response_id": None, "status": "submission_unknown"}
        with pytest.raises(ValueError, match="reconcile"):
            await example.resume(client, checkpoint)
        assert len(records) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("operation", ["submit", "poll", "cancel"])
@pytest.mark.parametrize("status", ["queued", "in_progress", "completed"])
@pytest.mark.parametrize(
    "details",
    [
        {"error": {"code": "server_error", "message": "Synthetic failure"}},
        {"incomplete_details": {"reason": "max_output_tokens"}},
    ],
)
async def test_conflicting_reply_retains_only_id_and_unknown_status(
    harness: Any, operation: str, status: str, details: Any
) -> None:
    client, checkpoint, records, steps = harness
    conflict = httpx2.Response(200, json={**response(status).json(), **details})
    steps.extend([conflict] if operation == "submit" else [response("queued"), conflict])
    async with client:
        result = await example.submit(
            client, checkpoint, model="synthetic-model", text="Synthetic task", window="2h", consent=True
        )
        if operation != "submit":
            result = await example.resume(client, checkpoint, cancel=operation == "cancel")
        assert example.describe(result) == "unknown status: inspect before taking further action"
        assert json.loads(checkpoint.read_text()) == {"response_id": "resp_synthetic", "status": "unknown"}
        assert len(records) == (1 if operation == "submit" else 2)


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid_id", [" ", {"content": "Synthetic"}])
async def test_malformed_checkpoint_sends_nothing(harness: Any, invalid_id: Any) -> None:
    client, checkpoint, records, steps = harness
    checkpoint.write_text(json.dumps({"response_id": invalid_id, "status": "queued"}))
    original = checkpoint.read_bytes()
    steps.append(response("cancelled"))
    async with client:
        with pytest.raises(ValueError, match="reconcile"):
            await example.resume(client, checkpoint, cancel=True)
        assert checkpoint.read_bytes() == original
        assert not records


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("terminal", "later"),
    [
        ("completed", response("in_progress")),
        ("completed", response("failed")),
        ("completed", httpx2.Response(200, json={**response("completed").json(), "incomplete_details": {}})),
        ("failed", response("completed")),
        ("incomplete", response("completed")),
        ("cancelled", response("completed")),
    ],
)
async def test_repeat_poll_cannot_overturn_terminal_status(harness: Any, terminal: str, later: httpx2.Response) -> None:
    client, checkpoint, records, steps = harness
    steps.extend([response("queued"), response(terminal), later, response(terminal)])
    async with client:
        await example.submit(
            client, checkpoint, model="synthetic-model", text="Synthetic task", window="8h", consent=True
        )
        assert (await example.resume(client, checkpoint)).status == terminal
        saved = checkpoint.read_bytes()
        with pytest.raises(ValueError, match="terminal"):
            await example.resume(client, checkpoint)
        assert checkpoint.read_bytes() == saved
        assert (await example.resume(client, checkpoint)).status == terminal
        assert [req.method for req in records] == ["POST", "GET", "GET", "GET"]
