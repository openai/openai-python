import math
import time
import uuid
import inspect
import logging
import concurrent.futures
from typing import Literal, TypeVar, Callable, NoReturn, Awaitable, Generator
from threading import TIMEOUT_MAX
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

import anyio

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
rate_limit_deadline: ContextVar[float | None] = ContextVar("openai_rate_limit_deadline", default=None)
saved_error_bytes: ContextVar[int | None] = ContextVar("openai_saved_error_bytes", default=None)
admitted_retry_hint: ContextVar[tuple[object, Callable[[], float]] | None] = ContextVar(
    "openai_admitted_retry_hint", default=None
)


@contextmanager
def rate_limit_retry_budget(seconds: float, *, max_saved_error_bytes: int | None = None) -> Generator[None, None, None]:
    """Set a shared deadline for HTTP 429 retries in this context.

    The deadline applies to server delays and normal backoff. The budget starts
    on entry and can allow server delays beyond the 120-second default. Nested
    budgets can only shorten it. It does not time out a send.

    Before a streamed retry, the SDK can save a complete 429 up to the
    selected number of decoded bytes (default 4 MiB). Zero skips this read.
    Nested scopes can only lower an explicit allowance.
    """
    if not 0 <= seconds <= TIMEOUT_MAX:
        raise ValueError(f"seconds must be between 0 and {TIMEOUT_MAX}")
    if max_saved_error_bytes is not None and (type(max_saved_error_bytes) is not int or max_saved_error_bytes < 0):
        raise ValueError("max_saved_error_bytes must be a non-negative integer")
    outer_bytes = saved_error_bytes.get()
    if outer_bytes is not None:
        max_saved_error_bytes = (
            outer_bytes if max_saved_error_bytes is None else min(outer_bytes, max_saved_error_bytes)
        )
    deadline = time.monotonic() + seconds
    outer = rate_limit_deadline.get()
    token = rate_limit_deadline.set(deadline if outer is None else min(outer, deadline))
    bytes_token = saved_error_bytes.set(max_saved_error_bytes)
    try:
        yield
    finally:
        saved_error_bytes.reset(bytes_token)
        rate_limit_deadline.reset(token)


@dataclass
class RateLimitWait:
    """Keep the deadline, optional hint and original response until the next API dispatch."""

    time_remaining: Callable[[], float]
    original_delay: float | None
    source: DelaySource
    retry_at: float | None
    request_id: str | None
    reject: Callable[[], NoReturn]
    backoff: float | None = None
    eligible: bool | None = None


def wait_budget(delay: float, retry_at: float | None, remaining: Callable[[], float]) -> tuple[float, float]:
    if retry_at is None:
        return delay, remaining()
    # HTTP dates use wall time, but deadlines use monotonic clocks. Sample
    # them together, and recheck a refusal in case the reads were interrupted.
    delay = max(0.0, retry_at - time.time())
    left = remaining()
    if delay >= left > 0:
        delay = max(0.0, retry_at - time.time())
        left = remaining()
    return delay, left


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
    return Observation() if enabled or rate_limit_deadline.get() is not None else None


@dataclass(slots=True, repr=False)
class UnobservedSend:
    """Connect a newly bounded 429 read to its retry loop without extra send arguments."""

    request: object | None
    observation: "Observation | None" = None


unobserved_send: ContextVar[UnobservedSend | None] = ContextVar("openai_unobserved_send", default=None)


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
        self.rate_limit_wait: RateLimitWait | None = None
        self.deferred_wait: RateLimitWait | None = None

    @property
    def pending_wait(self) -> RateLimitWait | None:
        return self.rate_limit_wait or self.deferred_wait

    def activate_wait(self) -> RateLimitWait | None:
        # An AnyIO deadline can first appear at any await before dispatch.
        pending = self.deferred_wait
        if pending is not None and pending.time_remaining() < math.inf:
            self.rate_limit_wait, self.deferred_wait = pending, None
            return pending
        return None

    def rate_limit_hint(self) -> tuple[float, DelaySource] | None:
        pending = self.rate_limit_wait
        if self.status_code != 429 or pending is None or pending.original_delay is None:
            return None
        # Only HTTP dates account for time spent in a retry callback.
        delay = pending.original_delay if pending.retry_at is None else max(0.0, pending.retry_at - time.time())
        return delay, pending.source

    def check_retry(self, delay: float = 0) -> None:
        # Dispatch and token exchanges use their own delay, even if an
        # earlier API response is still available for a late refusal.
        self.activate_wait()
        self.checked_wait(delay, api_wait=False)

    def checked_wait(self, delay: float, *, api_wait: bool = True) -> float:
        if self._check_cancelled is not None:
            self._check_cancelled()
        pending = self.rate_limit_wait
        if pending is None:
            return delay
        retry_at = (
            pending.retry_at if api_wait and self.status_code == 429 and pending.original_delay is not None else None
        )
        delay, remaining = wait_budget(delay, retry_at, pending.time_remaining)
        if delay >= remaining:
            self.status_code, self.request_id = 429, pending.request_id
            self.stop_reason = "retry_delay_exceeded"
            pending.reject()
        return delay

    def reset_response(self) -> None:
        # A stop during backoff still belongs to the previous attempt.
        self.check_retry()
        # Credential acquisition can fail before the next API dispatch.
        self.status_code = self.request_id = None

    def begin_attempt(self) -> None:
        # Also covers stops during request preparation and credential refresh.
        self.check_retry()
        self.rate_limit_wait = None
        self.deferred_wait = None
        self.attempts += 1

    async def begin_async_attempt(self) -> None:
        if self.pending_wait is not None or rate_limit_deadline.get() is not None:
            await anyio.lowlevel.checkpoint_if_cancelled()
        self.begin_attempt()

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
    def measure_wait(self, delay: float) -> Generator[float, None, None]:
        delay = self.checked_wait(delay)
        started = time.monotonic()
        try:
            yield delay
        finally:
            self.total_wait += time.monotonic() - started

    def finish(self, outcome: Literal["success", "error", "cancelled"]) -> CallFinishedEvent:
        if outcome == "cancelled" and (pending := self.pending_wait) is not None:
            # Preparation cleared the response, but no new attempt was sent.
            self.status_code, self.request_id = 429, pending.request_id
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
