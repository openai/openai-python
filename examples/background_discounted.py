"""Offline, explicit migration to discounted background Responses. No live mode."""

from __future__ import annotations

import json
import asyncio
import argparse
import tempfile
from typing import Literal, Awaitable, AsyncGenerator
from pathlib import Path
from contextlib import asynccontextmanager

import httpx2

from openai import AsyncOpenAI
from openai.types.responses import Response

Window = Literal["2h", "8h"]


def require_response_id(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing or invalid response ID. Please reconcile the original submission.")
    return value


def job_status(response: Response) -> str:
    if response.status in ("failed", "incomplete", "cancelled"):
        return response.status
    if (
        response.status in ("queued", "in_progress", "completed")
        and response.error is None
        and response.incomplete_details is None
    ):
        return response.status
    return "unknown"


def save_response(checkpoint: Path, response: Response) -> None:
    """Atomically replace the local job marker as soon as an ID is available."""
    response_id = require_response_id(getattr(response, "id", None))
    with tempfile.NamedTemporaryFile(mode="w", dir=checkpoint.parent, delete=False) as file:
        temporary = Path(file.name)
        json.dump({"response_id": response_id, "status": job_status(response)}, file)
    try:
        temporary.replace(checkpoint)
    finally:
        temporary.unlink(missing_ok=True)


@asynccontextmanager
async def checkpointed_call(client: AsyncOpenAI) -> AsyncGenerator[AsyncOpenAI, None]:
    """Let the caller save one reply before a completion callback can interrupt it."""
    observer = getattr(client, "_on_call_finished", None)
    if observer is None:
        yield client.with_options(max_retries=0)
        return

    # Older SDKs have no observers. Only defer a call that returned a response.
    from openai import CallFinishedEvent, _retry

    finished: CallFinishedEvent | None = None

    def capture(event: CallFinishedEvent) -> Awaitable[None] | None:
        nonlocal finished
        if event.outcome != "success":
            return observer(event)
        finished = event
        return None

    try:
        yield client.with_options(max_retries=0, on_call_finished=capture)
    finally:
        if finished is not None:
            await _retry.notify_async(observer, finished)


async def submit(
    client: AsyncOpenAI,
    checkpoint: Path,
    *,
    model: str,
    text: str,
    window: Window,
    consent: bool,
) -> Response:
    """Create one job. Reuse its checkpoint to prevent duplicate submissions."""
    if consent is not True:
        raise ValueError("Explicit consent to Standard processing and the selected window is required")
    if window not in ("2h", "8h"):
        raise ValueError("Choose 2h or 8h; never substitute an unsupported window")
    # The path identifies one logical job. Exclusive creation rejects redelivery.
    # Save before sending: a lost submit reply must never cause an automatic replay.
    with checkpoint.open("x") as file:
        json.dump({"response_id": None, "status": "submission_unknown"}, file)
    async with checkpointed_call(client) as sdk:
        response = await sdk.responses.create(
            model=model,
            input=text,
            service_tier="default",
            background=True,
            stream=False,
            store=False,
            background_options={"completion_window": window},
        )
        save_response(checkpoint, response)
    return response


async def resume(client: AsyncOpenAI, checkpoint: Path, *, cancel: bool = False) -> Response:
    """Check or cancel the existing response; never submit a replacement."""
    state = json.loads(checkpoint.read_text())
    response_id = require_response_id(state.get("response_id"))
    async with checkpointed_call(client) as sdk:
        response = await sdk.responses.cancel(response_id) if cancel else await sdk.responses.retrieve(response_id)
        if getattr(response, "id", None) != response_id:
            raise ValueError("Response ID does not match the checkpoint")
        previous = state.get("status")
        if previous in ("completed", "failed", "incomplete", "cancelled") and job_status(response) != previous:
            raise ValueError("Reply conflicts with the saved terminal status. Reconcile the original response.")
        save_response(checkpoint, response)
    return response


def describe(response: Response) -> str:
    status = job_status(response)
    if status == "completed":
        return "completed: terminal success"
    if status in ("queued", "in_progress"):
        return f"{status}: pending; resume with the saved ID"
    if status in ("failed", "incomplete", "cancelled"):
        return f"{status}: terminal without success"
    return "unknown status: inspect before taking further action"


async def main(window: Window) -> None:
    """Simulate acceptance and a restart, using only synthetic data in memory."""
    reads = 0

    def respond(request: httpx2.Request) -> httpx2.Response:
        nonlocal reads
        if request.method == "POST":
            status = "queued"
        else:
            reads += 1
            status = "in_progress" if reads == 1 else "completed"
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

    async with AsyncOpenAI(
        api_key="synthetic-key",
        base_url="https://synthetic.invalid/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(respond)),
    ) as client:
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "synthetic-job.json"
            accepted = await submit(
                client, checkpoint, model="synthetic-model", text="Synthetic task", window=window, consent=True
            )
            print(describe(accepted))
            # A restarted worker needs only the checkpoint and the same project/client.
            print(describe(await resume(client, checkpoint)))
            print(describe(await resume(client, checkpoint)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window", required=True, choices=("2h", "8h"), help="Explicit simulated selection")
    args = parser.parse_args()
    asyncio.run(main(args.window))
