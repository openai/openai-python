"""Run python examples/embedding_queue.py offline without credentials.

Workers in this process share a queue. Supply pre-tokenized inputs for the selected
model. Keep each input and its tokens intact. Set the demo limits to match your
own budget. Use a shared external coordinator for multiple processes.
Embeddings are replay-safe, but retries can still incur charges. This example
never changes models or pricing tiers. Completed jobs are never resubmitted.
"""

from __future__ import annotations

import re
import math
import time
import heapq
import random
import asyncio
import concurrent.futures
from datetime import datetime, timezone
from functools import partial
from collections import Counter
from dataclasses import field, dataclass
from email.utils import parsedate_to_datetime
from collections.abc import Iterable

import anyio
import httpx2

from openai import AsyncOpenAI, OpenAIError, APIStatusError, CallFinishedEvent, _retry
from openai.types import CreateEmbeddingResponse
from openai._exceptions import SubjectTokenProviderError

# Embeddings request limits apply even when the local rate budget is higher.
MAX_INPUT_TOKENS = 8_192
MAX_INPUTS = 2_048
MAX_REQUEST_TOKENS = 300_000

BILLING_SCOPES = {
    "billing_not_active": "organization",
    "credit_balance_exhausted": "organization",
    "organization_spend_limit_exceeded": "organization",
    "organization_usage_limit_exceeded": "organization",
    "project_spend_limit_exceeded": "project",
    "api_key_spend_limit_exceeded": "key",
}


def show_billing_notice(code: str) -> None:
    # Use fixed text. Keep profile aliases and server-provided details out of logs.
    if code == "api_key_spend_limit_exceeded":
        print("Paused key jobs. Review the key limit at https://platform.openai.com/api-keys")
    elif code == "project_spend_limit_exceeded":
        print("Paused project jobs. Select the project and review its limits at https://platform.openai.com/settings/")
    elif code in ("billing_not_active", "credit_balance_exhausted"):
        print(
            "Paused organization jobs. Check billing at https://platform.openai.com/settings/organization/billing/overview"
        )
    else:
        print("Paused organization jobs. Review limits at https://platform.openai.com/settings/organization/limits")


@dataclass(frozen=True)
class Scope:
    kind: str
    name: str = field(repr=False)  # Local alias, never a credential.


@dataclass(frozen=True)
class Profile:
    # Configure the client for this organization, project and key. Reuse each
    # alias only for profiles that share that scope. Aliases never change routing.
    client: AsyncOpenAI = field(repr=False)
    organization: str = field(repr=False)
    project: str = field(repr=False)
    key: str = field(repr=False)

    @property
    def scopes(self) -> tuple[Scope, ...]:
        return (Scope("organization", self.organization), Scope("project", self.project), Scope("key", self.key))


@dataclass(frozen=True)
class Job:
    name: str
    inputs: list[list[int]]
    profile: Profile
    rate_scope: str  # Same project/model limit pool must use the same alias.


@dataclass
class Budget:
    requests: int = 0
    tokens: int = 0
    reset_at: float = 0
    blocked_until: float = 0


@dataclass
class Result:
    state: str
    attempts: int = 0
    error: Exception | None = field(default=None, repr=False)
    scope: Scope | None = field(default=None, repr=False)
    output: CreateEmbeddingResponse | None = None
    _claim: object | None = field(default=None, init=False, repr=False, compare=False)


def has_all_embeddings(body: object, count: int) -> bool:
    """Each input needs one usable vector. Results can arrive out of order."""
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, list):
        return False
    missing = set(range(count))
    for item in data:
        if not isinstance(item, dict):
            return False
        index, vector = item.get("index"), item.get("embedding")
        if type(index) is not int or index not in missing:
            return False
        if not isinstance(vector, list) or not vector:
            return False
        if not all(type(value) in (int, float) and math.isfinite(value) for value in vector):
            return False
        missing.remove(index)
    return not missing


def batches(inputs: list[list[int]], token_limit: int) -> list[list[list[int]]]:
    """Pack whole inputs; a single oversized input needs caller correction."""
    token_limit = min(token_limit, MAX_REQUEST_TOKENS)
    packed: list[list[list[int]]] = []
    current: list[list[int]] = []
    size = 0
    for tokens in inputs:
        if not tokens or len(tokens) > min(token_limit, MAX_INPUT_TOKENS):
            raise ValueError("An individual input is empty or exceeds the model limit or token budget")
        if len(current) == MAX_INPUTS or size + len(tokens) > token_limit:
            packed.append(current)
            current, size = [], 0
        current.append(tokens)
        size += len(tokens)
    if current:
        packed.append(current)
    return packed


def duration(value: str) -> float | None:
    """Parse Retry-After seconds/dates and compact reset hints such as 1m2s."""
    try:
        seconds = float(value)
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            pass
        else:
            if date.tzinfo is None:
                # HTTP asctime dates omit the zone. Check the weekday and exact spelling before assuming UTC.
                canonical = time.asctime(date.timetuple())
                padded = f"{canonical[:8]}{date.day:02d}{canonical[10:]}"
                if len(canonical) != 24 or value.strip(" \t") not in (canonical, padded):
                    return None
                date = date.replace(tzinfo=timezone.utc)
            return max(0.0, (date - datetime.now(timezone.utc)).total_seconds())
        parts = re.fullmatch(
            r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?", value
        )
        if not parts or not any(parts.groups()):
            return None
        seconds = sum(float(n or 0) * scale for n, scale in zip(parts.groups(), (3600, 60, 1, 0.001), strict=True))
    return seconds if math.isfinite(seconds) and seconds >= 0 else None


@dataclass
class QueueRunner:
    model: str
    request_limit: int = 10
    token_limit: int = 100
    window: float = 1
    max_attempts: int = 3
    deadline: float = 5
    budgets: dict[str, Budget] = field(default_factory=dict)
    paused: dict[Scope, str] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    _unsettled: dict[object, tuple[Scope, ...]] = field(default_factory=dict, init=False, repr=False)

    def resume_after_billing_change(self, scope: Scope, *, reconciled: Iterable[Result] = ()) -> None:
        """Confirm the billing change first. Pass only unknown results independently reconciled by the operator."""
        for result in reconciled:
            if result._claim is not None and scope in self._unsettled.get(result._claim, ()):
                del self._unsettled[result._claim]
        if any(scope in scopes for scopes in self._unsettled.values()):
            raise RuntimeError("Wait for matching sends to finish and reconcile unknown outcomes before resuming")
        self.paused.pop(scope, None)

    def _capacity_wait(self, job: Job, tokens: int, now: float) -> float:
        budget = self.budgets.get(job.rate_scope)
        if budget is None:
            return 0.0
        wait = max(0.0, budget.blocked_until - now)
        if budget.requests >= self.request_limit or budget.tokens + tokens > self.token_limit:
            wait = max(wait, budget.reset_at - now)
        return wait

    async def reserve(
        self, job: Job, tokens: int, end: float, *, waiter: asyncio.Future[None] | None = None
    ) -> Scope | None:
        while True:
            async with self.lock:
                if waiter is not None and waiter.cancelled():
                    raise asyncio.CancelledError
                if scope := next((s for s in job.profile.scopes if s in self.paused), None):
                    return scope
                now = asyncio.get_running_loop().time()
                if now >= end:
                    raise asyncio.TimeoutError("Queue deadline exceeded")
                budget = self.budgets.setdefault(job.rate_scope, Budget())
                if now >= budget.reset_at:
                    budget.requests, budget.tokens = 0, 0
                    budget.reset_at = now + self.window
                wait = self._capacity_wait(job, tokens, now)
                if not wait:
                    budget.requests += 1
                    budget.tokens += tokens
                    return None
            wait += random.uniform(0, 0.01)
            if now + wait >= end:
                raise asyncio.TimeoutError("Queue deadline precedes next available capacity")
            await asyncio.sleep(wait)

    async def _attempt(self, job: Job, tokens: int, end: float, progress: dict[str, Result]) -> Result:
        loop = asyncio.get_running_loop()
        previous = progress[job.name]
        attempts = previous.attempts
        last_error = previous.error

        def settle(waiter: asyncio.Future[None], _request: object = None) -> None:
            if not waiter.done():
                waiter.set_result(None)

        def rejection(error: APIStatusError) -> Result:
            headers = error.response.headers
            stop = headers.get("x-should-retry") == "false"
            kind = BILLING_SCOPES.get(str(error.code))
            scope = next((s for s in job.profile.scopes if s.kind == kind), None)
            # Trust this signal only from your configured OpenAI endpoint.
            # A code/type alone, especially insufficient_quota, is ambiguous.
            if error.status_code == 429 and stop and scope is not None:
                if scope not in self.paused:
                    self.paused[scope] = str(error.code)
                    show_billing_notice(str(error.code))
                return Result("paused", attempts, error, scope)
            if stop or error.status_code not in (429, 503):
                return Result("failed", attempts, error)
            try:
                milliseconds = float(headers.get("retry-after-ms", ""))
            except ValueError:
                milliseconds = None
            if milliseconds is not None and (not math.isfinite(milliseconds) or milliseconds < 0):
                milliseconds = None
            delay = milliseconds / 1000 if milliseconds is not None else duration(headers.get("retry-after", ""))
            if delay is None:
                # A retry can fit before the entire pool refills. Use reset times only as a fallback.
                delay = 0.05 * 2 ** (attempts - 1)
                for limit in ("requests", "tokens", "project-requests", "project-tokens"):
                    reset = duration(headers.get(f"x-ratelimit-reset-{limit}", ""))
                    if reset is not None:
                        delay = max(delay, reset)
            delay += random.uniform(0, 0.01)
            now = loop.time()
            # Share the cooldown, even when another worker owns the next job.
            budget = self.budgets[job.rate_scope]
            budget.blocked_until = max(budget.blocked_until, now + delay)
            if now + delay >= end or attempts == self.max_attempts:
                return Result("failed", attempts, error)
            return Result("deferred", attempts, error)

        async def send(claim: object, pending: Result, waiter: asyncio.Future[None]) -> Result:
            nonlocal attempts, last_error
            # The event loop can start this task after a pause or deadline. Admit and charge here.
            # Capture the SDK result without waiting on telemetry. The queue must
            # record the response and any billing pause before the next await.
            events: list[CallFinishedEvent] = []
            observer = job.profile.client._on_call_finished
            client = job.profile.client.with_options(max_retries=0, on_call_finished=events.append)
            scope = await self.reserve(job, tokens, end, waiter=waiter)
            if scope is not None:
                return Result("paused", attempts, last_error, scope)
            attempts += 1
            self._unsettled[claim] = job.profile.scopes
            progress[job.name] = pending
            try:
                response = await client.embeddings.with_raw_response.create(
                    model=self.model, input=job.inputs, encoding_format="float"
                )
            except (asyncio.CancelledError, concurrent.futures.CancelledError):
                if events and events[0].attempts_sent == 0:
                    progress[job.name] = previous
                raise
            except Exception as error:
                # A key supplier can raise its own HTTP error. Only the final
                # embedding response can pause this account or schedule a retry.
                event = events[0] if events else None
                if isinstance(error, SubjectTokenProviderError) or (event is not None and event.attempts_sent == 0):
                    progress[job.name] = Result("failed", attempts, error)
                elif isinstance(error, APIStatusError) and event is not None and event.status_code == error.status_code:
                    last_error = error
                    progress[job.name] = rejection(error)
                else:
                    raise
            else:
                try:
                    # Check the JSON before parsing can turn a boolean into a float.
                    if not has_all_embeddings(response.http_response.json(), len(job.inputs)):
                        raise ValueError("Expected one nonempty vector of finite numbers per input index")
                    output = response.parse()
                except (ValueError, OverflowError, OpenAIError) as error:
                    # The service may have processed the batch. Keep the original unknown result for reconciliation.
                    pending.error = error
                else:
                    progress[job.name] = Result("completed", attempts, output=output)
            finally:
                if events and observer is not None:
                    # During cancellation cleanup the timer can no longer interrupt a slow observer.
                    with anyio.move_on_after(0 if waiter.done() else None):
                        await _retry.notify_async(observer, events[0])
            return progress[job.name]

        if loop.time() >= end:
            return Result("failed", attempts, last_error or asyncio.TimeoutError("Queue deadline exceeded"))
        claim = object()
        pending = Result("unknown", attempts + 1)
        try:
            # Cancelling run() cancels this waiter before the worker gets another turn.
            # Check it at admission, even when a capacity wait has just ended.
            waiter: asyncio.Future[None] = loop.create_future()
            request = asyncio.create_task(send(claim, pending, waiter))
            request.add_done_callback(partial(settle, waiter))
            timer = loop.call_at(end, settle, waiter)
            try:
                await waiter
                if not request.done():
                    raise asyncio.TimeoutError("Queue deadline exceeded")
                return request.result()
            finally:
                timer.cancel()
                request.cancel()
                await asyncio.gather(request, return_exceptions=True)
        except (OpenAIError, asyncio.TimeoutError) as error:
            if progress[job.name] is not pending:
                # A transport can still return a response during timeout cleanup.
                if progress[job.name].state in ("completed", "paused", "failed"):
                    return progress[job.name]
                return Result("failed", attempts, last_error or error)
            pending.error = error
            return pending
        finally:
            if progress[job.name] is pending:
                # A live request cannot be reconciled. Expose its claim only once it ends uncertain.
                pending._claim = claim
            else:
                self._unsettled.pop(claim, None)

    async def run(
        self, jobs: list[Job], workers: int = 3, *, progress: dict[str, Result] | None = None
    ) -> dict[str, Result]:
        """Keep progress after cancellation; reconcile unknown outcomes before replay.

        If you may cancel and reuse this runner, pass a fresh progress dictionary
        and keep it. You need its original unknown results to reconcile those
        sends before resuming a billing pause. Completed outputs stay available,
        active sends remain unknown, and work that never started stays unsent.
        A deferred result retains a known rejection during its retry wait.
        Fix billing before resuming paused work. Never replay unknown outcomes.
        Use result.scope to select the affected account in a private UI.
        Never print scope aliases or raw exceptions.
        """
        if progress is not None and progress:
            raise ValueError("Use a fresh empty progress dictionary")
        if workers < 1 or self.max_attempts < 1 or self.request_limit < 1 or self.token_limit < 1 or self.window <= 0:
            raise ValueError("Workers, attempts and capacity settings must be positive")
        if len({job.name for job in jobs}) != len(jobs):
            raise ValueError("Job names must be unique; do not enqueue duplicate submissions")
        # Check the whole submission before a worker can complete a job.
        # Keep each pool in submission order, including retries that finish out of order.
        pools: dict[str, list[tuple[int, Job, int, float | None]]] = {}
        busy: Counter[str] = Counter()
        order: list[str] = []
        for index, job in enumerate(jobs):
            tokens = sum(map(len, job.inputs))
            if (
                not 0 < len(job.inputs) <= MAX_INPUTS
                or any(not 0 < len(item) <= MAX_INPUT_TOKENS for item in job.inputs)
                or tokens > min(self.token_limit, MAX_REQUEST_TOKENS)
            ):
                raise ValueError("Split whole inputs with batches() before enqueueing")
            pools.setdefault(job.rate_scope, []).append((index, job, tokens, None))
            order.append(job.rate_scope)
        results: dict[str, Result] = progress if progress is not None else {}
        results.update((job.name, Result("unsent")) for job in jobs)

        front = 0

        def take() -> tuple[int, Job, int, float | None]:
            nonlocal front
            # Check one head per pool. Prefer ready work and spread concurrent workers across pools.
            now = asyncio.get_running_loop().time()

            def priority(pool: str) -> tuple[float, int, int]:
                index, job, tokens, _ = pools[pool][0]
                return self._capacity_wait(job, tokens, now), busy[pool], index

            # A ready, idle pool at the front wins without scanning every independent pool.
            while order[front] not in pools or pools[order[front]][0][0] != front:
                front += 1
            pool = order[front]
            if priority(pool)[:2] != (0.0, 0):
                pool = min(pools, key=priority)
            item = heapq.heappop(pools[pool])
            if not pools[pool]:
                del pools[pool]
            busy[pool] += 1
            return item

        async def worker() -> None:
            nonlocal front
            while pools:
                index, job, tokens, end = take()
                if end is None:
                    end = asyncio.get_running_loop().time() + self.deadline
                try:
                    result = await self._attempt(job, tokens, end, results)
                    results[job.name] = result
                    if result.state == "deferred":
                        # Let this worker take ready work while the pool cools down.
                        heapq.heappush(pools.setdefault(job.rate_scope, []), (index, job, tokens, end))
                        front = min(front, index)
                finally:
                    busy[job.rate_scope] -= 1

        tasks = [asyncio.create_task(worker()) for _ in range(workers)]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        # Paused results remain with the caller. Resume and requeue only those jobs
        # after billing changes; never replay completed jobs. In-flight requests
        # may finish after another worker pauses their scope.
        return results


async def main() -> None:
    sends = 0

    def respond(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1:
            return httpx2.Response(
                429,
                json={"error": {"code": "rate_limit_exceeded", "message": "synthetic throttle"}},
                headers={"retry-after-ms": "1"},
            )
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "data": [{"object": "embedding", "index": 0, "embedding": [0.5]}],
                "model": "synthetic-embedding-model",
                "usage": {"prompt_tokens": 2, "total_tokens": 2},
            },
        )

    async with AsyncOpenAI(
        api_key="synthetic-key",
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(respond), trust_env=False),
    ) as client:
        runner = QueueRunner("synthetic-embedding-model", token_limit=3)
        jobs = [
            Job(str(i), batch, Profile(client, "demo-org", "demo-project", "demo-key"), "demo/embeddings")
            for i, batch in enumerate(batches([[1, 2], [3, 4]], runner.token_limit))
        ]
        results = await runner.run(jobs)
        print(f"Completed {sum(r.state == 'completed' for r in results.values())} jobs in {sends} sends")


if __name__ == "__main__":
    asyncio.run(main())
