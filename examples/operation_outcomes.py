"""Count application starts, HTTP attempts and completed work separately.

Run `python -m examples.operation_outcomes` from the checkout root with
this SDK installed. Only the background job delivers a receipt. The example
uses a mock transport and needs no API key.

The task is to put one completion receipt in a local inbox. Keep the same
operation across fresh calls. For example, two creates with [400] and
[429, 200] show one fresh call and one SDK retry. The error statuses alone
cannot prove that only one create started work.

Before comparing rates, reconcile starts and sends with independent records.
Use all starts for failed creates per job and stream starts for disconnects.
Keep polls, cancellations and sends without headers separate. Check the
result your application needs and count receipts from the system that commits
the work. This mock cannot measure proxy retries, charges or service effects.
"""

from __future__ import annotations

import asyncio
from time import monotonic
from uuid import UUID, uuid4, uuid5
from typing import Literal, Callable, Awaitable
from pathlib import Path
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from dataclasses import field, dataclass

import httpx2

from openai import AsyncOpenAI, CallFinishedEvent, __version__
from examples import stream_outcomes, background_discounted
from openai.types.responses import Response

Action = Literal["create", "retrieve", "cancel"]
Reply = Response | stream_outcomes.StreamOutcome


@dataclass(frozen=True)
class Receipt:
    job: UUID
    written_at: float = field(default_factory=monotonic)


@dataclass
class Invocation:
    action: Action
    # Position within this call is the send number. None means no headers.
    statuses: list[int | None] = field(default_factory=list)
    sdk_outcome: str | None = None
    sdk_sends: int | None = None
    call_id: str | None = field(default=None, repr=False)
    result: str = "unknown"
    matched: bool = True
    confirmed_rejections: int = 0

    @property
    def linked(self) -> bool:
        return self.matched and bool(self.call_id) and self.sdk_sends == len(self.statuses)

    def finished(self, event: CallFinishedEvent) -> None:
        # Copy only the fields we need. In particular, drop the request ID.
        # Two callbacks in one scope break the link.
        self.call_id = event.call_id if self.sdk_sends is None else None
        self.sdk_outcome = event.outcome
        self.sdk_sends = event.attempts_sent


@dataclass
class Operation:
    """One local job. Elapsed times are in seconds from the start."""

    route = "POST /v1/responses"
    sdk_version = __version__
    key: UUID = field(default_factory=uuid4)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    started: float = field(default_factory=monotonic)
    calls: list[Invocation] = field(default_factory=list)
    outcome: str = "unknown"
    blocked: bool = False
    stop_requested: bool = False
    elapsed: float = 0
    inbox: list[Receipt] = field(default_factory=list, repr=False)
    _completed_at: float | None = None
    _target: UUID | None = field(default=None, repr=False)

    def stop_locally(self, reason: Literal["blocked", "user_stop"]) -> None:
        if reason == "blocked":
            self.blocked = True
        else:
            self.stop_requested = True
            if self.first_delivery is not None:
                return  # The job already delivered its result.
        self.outcome = reason
        self.elapsed = monotonic() - self.started

    def _matches(self, action: Action, request: httpx2.Request) -> bool:
        path = request.url.path
        if action == "create":
            return f"{request.method} {path}" == self.route
        if action == "retrieve":
            return request.method == "GET" and uuid5(self.key, path) == self._target
        return (
            request.method == "POST"
            and path.endswith("/cancel")
            and uuid5(self.key, path.removesuffix("/cancel")) == self._target
        )

    async def invoke(
        self,
        action: Action,
        respond: Callable[[httpx2.Request], httpx2.Response],
        work: Callable[[AsyncOpenAI], Awaitable[Reply]],
    ) -> None:
        """Run one SDK call at a time per job. Use the same checkpoint for follow-ups."""
        call = Invocation(action)
        self.calls.append(call)

        def send(request: httpx2.Request) -> httpx2.Response:
            if not self._matches(action, request):
                call.matched = False
            call.statuses.append(None)
            reply = respond(request)
            call.statuses[-1] = reply.status_code
            # Only our mock can confirm a rejection before execution. This
            # local extension is never inferred from an HTTP status or header.
            if not reply.is_success and reply.extensions.get("mock_rejected_before_execution") is True:
                call.confirmed_rejections += 1
            return reply

        # A dedicated mock and callback link sends to one invocation.
        # Retry waits alone cannot tell us whether the next send took place.
        try:
            async with AsyncOpenAI(
                api_key="synthetic-key",
                base_url="https://synthetic.invalid/v1",
                http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send), trust_env=False),
                on_call_finished=call.finished,
            ) as client:
                result = await work(client)
            if not call.matched:
                return
            if isinstance(result, stream_outcomes.StreamOutcome):
                if action != "create":
                    call.matched = False
                    return
                call.result = result.kind
                if result.kind == "user_stop":
                    self.stop_requested = True
            else:
                response_id = getattr(result, "id", None)
                if not isinstance(response_id, str) or not response_id.strip():
                    return
                # Bind a poll or cancellation to the create without copying the
                # response ID or URL into the operation record.
                target = uuid5(self.key, f"/v1/responses/{response_id}")
                if action == "create":
                    self._target = target
                elif target != self._target:
                    call.matched = False
                    return
                call.result = background_discounted.job_status(result)
                if call.result == "completed" and not isinstance(getattr(result, "output", None), list):
                    call.result = "unknown"
                # Set stop_requested from the application, never from the HTTP status.
                if call.result == "cancelled" and self.stop_requested:
                    call.result = "user_stop"
            # A pre-existing receipt can't acknowledge this result, even if
            # both events have the same timestamp. The inbox is append-only.
            if (
                call.result == "completed"
                and self.outcome != "user_stop"
                and self._completed_at is None
                and call.linked
                and call.sdk_outcome == "success"
                and not self.deliveries
            ):
                self._completed_at = monotonic()
        finally:
            # An interrupted read of this job cannot undo its verified result.
            # Keep the call's own outcome and let errors and cancellation propagate.
            interrupted_recheck = (
                self.outcome == "completed"
                and action == "retrieve"
                and bool(call.statuses)
                and call.linked
                and call.sdk_outcome in ("error", "cancelled")
            )
            if self.outcome != "user_stop" and not interrupted_recheck:
                self.outcome = call.result
            self.elapsed = monotonic() - self.started

    @property
    def deliveries(self) -> list[Receipt]:
        """All inbox writes for this job, including premature or duplicate receipts."""
        return [receipt for receipt in self.inbox if receipt.job == self.key]

    @property
    def first_delivery(self) -> float | None:
        receipts = self.deliveries
        if receipts and self._completed_at is not None and receipts[0].written_at >= self._completed_at:
            return receipts[0].written_at - self.started
        return None

    @property
    def linked(self) -> bool:
        if not self.calls:
            return self.outcome in ("blocked", "user_stop")
        return all(call.linked for call in self.calls) and len({c.call_id for c in self.calls}) == len(self.calls)

    @property
    def create_statuses(self) -> list[int | None]:
        return [status for call in self.calls if call.action == "create" for status in call.statuses]

    @property
    def clean_completion(self) -> bool:
        # Require evidence that every earlier create was rejected before execution.
        statuses = self.create_statuses
        rejected = sum(c.confirmed_rejections for c in self.calls if c.action == "create")
        return (
            self.outcome == "completed"
            and len(self.deliveries) == 1
            and self.first_delivery is not None
            and self.linked
            and bool(statuses)
            and statuses[-1] is not None
            and 200 <= statuses[-1] < 300
            and rejected == len(statuses) - 1
        )


async def demo() -> list[Operation]:
    operations: list[Operation] = []
    inbox: list[Receipt] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        status = "queued" if request.method == "POST" else "completed"
        return httpx2.Response(200, json={"id": "resp_mock", "status": status, "output": []})

    with TemporaryDirectory() as directory:
        for consent in (False, True):
            job = Operation(inbox=inbox)
            operations.append(job)  # Register the start before validation, even if we never call the SDK.
            if not consent:
                job.stop_locally("blocked")
                continue
            checkpoint = Path(directory) / job.key.hex
            await job.invoke(
                "create",
                respond,
                lambda sdk, checkpoint=checkpoint: background_discounted.submit(
                    sdk, checkpoint, model="synthetic", text="Example", window="2h", consent=True
                ),
            )
            if job.outcome == "queued":
                await job.invoke(
                    "retrieve",
                    respond,
                    lambda sdk, checkpoint=checkpoint: background_discounted.resume(sdk, checkpoint),
                )
            if job.outcome == "completed":
                inbox.append(Receipt(job.key))

    job = Operation(inbox=inbox)
    operations.append(job)
    await job.invoke(
        "create",
        lambda _: httpx2.Response(200, headers={"content-type": "text/event-stream"}, text="data: [DONE]\n\n"),
        lambda sdk: stream_outcomes.consume(sdk, model="synthetic", stop=asyncio.Event()),
    )
    return operations


if __name__ == "__main__":
    for operation in asyncio.run(demo()):
        calls = [(call.action, call.statuses) for call in operation.calls]
        print(f"{operation.outcome}  calls={calls}  clean_completion={operation.clean_completion}")
