import time
import uuid
import inspect
import logging
import concurrent.futures
from typing import Literal, TypeVar, Callable, Awaitable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

RetryReason = Literal["http", "connection", "timeout"]
DelaySource = Literal["retry-after-ms", "retry-after", "backoff"]
StopReason = Literal[
    "success", "cancelled", "retries_exhausted", "streaming_body", "retry_delay_exceeded", "non_retryable", "error"
]


@dataclass(frozen=True, slots=True)
class RetryEvent:
    """One impending SDK retry wait, with delays in seconds.

    Attempt numbers are one-based positions in the retry budget, including
    attempts that fail before API dispatch. The next attempt can still be cancelled.
    """

    call_id: str
    status_code: int | None
    request_id: str | None
    attempt: int
    next_attempt: int
    max_attempts: int
    reason: RetryReason
    server_delay: float | None
    planned_delay: float
    delay_source: DelaySource


@dataclass(frozen=True, slots=True)
class CallFinishedEvent:
    """One SDK request through decoding or response handoff. Durations are in seconds.

    The counts include API sends after a token refresh and exclude token exchanges.
    """

    call_id: str
    status_code: int | None
    request_id: str | None
    outcome: Literal["success", "error", "cancelled"]
    stop_reason: StopReason
    attempts_sent: int
    retries_sent: int
    total_wait: float
    elapsed: float


RetryCallback = Callable[[RetryEvent], None]
CallFinishedCallback = Callable[[CallFinishedEvent], None]
AsyncRetryCallback = Callable[[RetryEvent], Awaitable[None] | None]
AsyncCallFinishedCallback = Callable[[CallFinishedEvent], Awaitable[None] | None]

_EventT = TypeVar("_EventT", RetryEvent, CallFinishedEvent)
log = logging.getLogger(__name__)


def notify(callback: Callable[[_EventT], object], event: _EventT) -> None:
    try:
        result = callback(event)
        if inspect.iscoroutine(result):
            # An untyped or decorated async callback can slip past the sync signature.
            result.close()
            log.warning("Async observer callbacks require AsyncOpenAI")
    except concurrent.futures.CancelledError:
        raise
    except Exception:
        # Callback exceptions can contain sensitive application data.
        log.debug("Ignoring SDK observer exception")


async def notify_async(callback: Callable[[_EventT], Awaitable[None] | None], event: _EventT) -> None:
    try:
        result = callback(event)
        if inspect.isawaitable(result):
            await result
    except concurrent.futures.CancelledError:
        raise
    except Exception:
        log.debug("Ignoring SDK observer exception")


_cancellation: ContextVar[tuple[object, Callable[[], None]] | None] = ContextVar("openai_cancellation", default=None)


@contextmanager
def cancellation_scope(client: object, check: Callable[[], None] | None) -> Generator[None, None, None]:
    if check is None:
        yield
        return
    token = _cancellation.set((client, check))
    try:
        yield
    finally:
        _cancellation.reset(token)


def observe(client: object, enabled: bool) -> "Observation | None":
    cancellation = _cancellation.get()
    if cancellation is not None and cancellation[0] is client:
        # Consume once, before any observer or credential callback can make a nested request.
        _cancellation.set(None)
        return Observation(cancellation[1])
    return Observation() if enabled else None


class Observation:
    """Mutable state scoped to one invocation of request(), never shared by client copies."""

    def __init__(self, check_cancelled: Callable[[], None] | None = None) -> None:
        self._check_cancelled = check_cancelled
        self.started = time.monotonic()
        self.call_id = uuid.uuid4().hex
        self.attempts = 0
        self.total_wait = 0.0
        self.stop_reason: StopReason = "error"
        self.status_code: int | None = None
        self.request_id: str | None = None

    def reset_response(self) -> None:
        # A stop during backoff still belongs to the previous attempt.
        if self._check_cancelled is not None:
            self._check_cancelled()
        # Credential acquisition can fail before the next API dispatch.
        self.status_code = self.request_id = None

    def begin_attempt(self) -> None:
        # Also covers stops during request preparation and credential refresh.
        if self._check_cancelled is not None:
            self._check_cancelled()
        self.attempts += 1

    def retry_event(
        self,
        *,
        attempt: int,
        max_retries: int,
        reason: RetryReason,
        server_delay: float | None,
        planned_delay: float,
        source: DelaySource,
    ) -> RetryEvent:
        return RetryEvent(
            call_id=self.call_id,
            status_code=self.status_code,
            request_id=self.request_id,
            attempt=attempt,
            next_attempt=attempt + 1,
            max_attempts=max_retries + 1,
            reason=reason,
            server_delay=server_delay,
            planned_delay=planned_delay,
            delay_source=source,
        )

    @contextmanager
    def measure_wait(self) -> Generator[None, None, None]:
        if self._check_cancelled is not None:
            self._check_cancelled()
        started = time.monotonic()
        try:
            yield
        finally:
            self.total_wait += time.monotonic() - started

    def finish(self, outcome: Literal["success", "error", "cancelled"]) -> CallFinishedEvent:
        return CallFinishedEvent(
            call_id=self.call_id,
            status_code=self.status_code,
            request_id=self.request_id,
            outcome=outcome,
            stop_reason=self.stop_reason if outcome == "error" else outcome,
            attempts_sent=self.attempts,
            retries_sent=max(self.attempts - 1, 0),
            total_wait=self.total_wait,
            elapsed=time.monotonic() - self.started,
        )
