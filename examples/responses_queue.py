"""Run offline from the checkout root with python -m examples.responses_queue.

One Pool coordinates independent, foreground text requests in one event loop.
Each Job is one intact prompt. No streams, tools, background work or tier changes.
"""

from __future__ import annotations

import json
import math
import random
import asyncio
from collections import deque
from dataclasses import field, dataclass
from collections.abc import Callable

import anyio
import httpx2

from openai import AsyncOpenAI, OpenAIError, RateLimitError, CallFinishedEvent, _retry
from openai.types.responses import Response
from examples.embedding_queue import Budget, duration
from examples.stateless_responses import completed_output


@dataclass
class Job:
    prompt: str = field(repr=False)
    input_estimate: int
    max_output_tokens: int
    state: str = "unsent"
    attempts: int = 0
    response: Response | None = field(default=None, repr=False)
    error: Exception | None = field(default=None, repr=False)

    @property
    def tokens(self) -> int:
        # Include framing in the input estimate and reasoning in the output cap.
        return self.input_estimate + self.max_output_tokens

    def receive(self, response: Response, body: object) -> None:
        self.response = response
        if response.status in ("failed", "cancelled", "incomplete"):
            self.state = response.status
        if completed_output(body) is None:
            return
        for item in response.output:
            if item.type == "message" and item.phase in (None, "final_answer"):
                for part in item.content:
                    if part.type == "refusal":
                        self.state = "refused"
                        return
                    if part.type == "output_text" and part.text.strip():
                        self.state = "completed"


def retry_delay(headers: httpx2.Headers, attempt: int) -> float:
    try:
        ms = float(headers.get("retry-after-ms", ""))
        if math.isfinite(ms) and ms >= 0:
            return ms / 1000
    except ValueError:
        pass  # A missing or malformed millisecond hint must not hide Retry-After.
    delay = duration(headers.get("retry-after", ""))
    if delay is not None:
        return delay
    # A retry can fit before the full reset. Use reset hints only as a fallback.
    limits = ("requests", "tokens", "project-requests", "project-tokens")
    reset = max(duration(headers.get(f"x-ratelimit-reset-{limit}", "")) or 0 for limit in limits)
    return reset or 0.5 * 2 ** min(attempt - 1, 4)


@dataclass
class Pool:
    requests: int
    tokens: int
    window: float = 60
    used: Budget = field(default_factory=Budget, init=False)

    async def reserve(self, pending: deque[Job], end: float, stopped: Callable[[], bool]) -> Job | None:
        while pending and not stopped() and (now := asyncio.get_running_loop().time()) < end:
            ready = self.used.blocked_until
            if ready <= now:
                if now >= self.used.reset_at:
                    self.used.requests = self.used.tokens = 0
                if self.used.requests < self.requests and self.used.tokens < self.tokens:
                    # Pick and charge the oldest job that fits without yielding to another worker.
                    for i, job in enumerate(pending):
                        if self.used.tokens + job.tokens <= self.tokens:
                            del pending[i]
                            if self.used.requests == 0:
                                self.used.reset_at = now + self.window
                            self.used.requests += 1
                            self.used.tokens += job.tokens
                            return job
                ready = self.used.reset_at + random.uniform(0, 0.01)
            if ready >= end:
                break
            await asyncio.sleep(ready - now)
        return None

    async def run(
        self, client: AsyncOpenAI, model: str, jobs: list[Job], *, timeout: float, workers: int = 3, attempts: int = 3
    ) -> None:
        if min(self.requests, self.tokens, workers, attempts) < 1 or not 0 < self.window < math.inf:
            raise ValueError("Use positive limits, workers and attempts and a finite positive window")
        if not 0 < timeout < math.inf:
            raise ValueError("Set a finite positive deadline for this submission")
        clock = asyncio.get_running_loop().time
        end = clock() + timeout
        observer = client._on_call_finished
        pending: deque[Job] = deque()
        for job in jobs:
            if job.state != "unsent":
                continue
            if min(job.input_estimate, job.max_output_tokens) < 1 or job.tokens > self.tokens:
                job.state = "blocked"
                job.error = ValueError("Check the input estimate and output cap against the full token allowance")
            else:
                job.state = "waiting"
                pending.append(job)

        async def worker() -> None:
            events: list[CallFinishedEvent] = []
            sdk = client.with_options(max_retries=0, on_call_finished=events.append if observer is not None else None)
            while pending:
                # Let the caller cancel on a reply before we charge the next job.
                await asyncio.sleep(0)
                job = await self.reserve(pending, end, signal.done)
                if job is None:
                    return
                job.attempts += 1
                job.state, job.error = "unknown", None
                try:
                    # Receive the reply in this task so cancellation can't race a finished child task.
                    with anyio.fail_after(end - clock()):
                        reply = await sdk.responses.with_raw_response.create(
                            model=model, input=job.prompt, max_output_tokens=job.max_output_tokens, store=False
                        )
                except RateLimitError as error:
                    job.error = error
                    if error.code != "rate_limit_exceeded":
                        job.state = "rejected"
                        continue
                    # error.body can omit evidence of a result outside the nested error.
                    # Keep a conflicting or unreadable reply unknown. Don't delay peers.
                    try:
                        denial = error.response.json()
                    except ValueError:
                        continue
                    if (
                        not isinstance(denial, dict)
                        or error.type == "insufficient_quota"
                        or any(denial.get(key) is not None for key in ("id", "output", "usage"))
                    ):
                        continue
                    job.state = "rejected"
                    headers = error.response.headers
                    # Repeated headers are comma-joined. Stop on a veto or multiple directives.
                    directive = headers.get("x-should-retry", "")
                    if directive.strip().lower() == "false" or "," in directive:
                        continue
                    # Share the wait even when this job has no attempts left.
                    delay = retry_delay(headers, job.attempts) + random.uniform(0, 0.01)
                    self.used.blocked_until = max(self.used.blocked_until, clock() + delay)
                    if job.attempts < attempts:
                        pending.append(job)
                except (OpenAIError, TimeoutError) as error:
                    job.error = error
                else:
                    try:
                        body = reply.http_response.json()
                        if isinstance(body, dict):
                            job.receive(reply.parse(to=Response), body)
                    except (ValueError, OpenAIError) as error:
                        job.error = error  # A send with no usable reply stays unknown.
                finally:
                    # Record the result before a slow observer can exhaust the deadline.
                    if observer is not None and events:
                        event = events.pop()
                        stopping = signal.done() or event.outcome == "cancelled"
                        with anyio.move_on_after(0 if stopping else end - clock()):
                            await _retry.notify_async(observer, event)

        tasks = [asyncio.create_task(worker()) for _ in range(min(workers, len(pending)))]
        group = asyncio.gather(*tasks)
        # Stop admission before cancelling workers. A transport may still return a reply.
        signal = asyncio.shield(group)
        try:
            await signal
        finally:
            # A cancelled worker can leave siblings running. Stop them before releasing unsent jobs.
            for task in tasks:
                task.cancel()
            try:
                # An enclosing AnyIO scope can cancel each await during cleanup.
                with anyio.CancelScope(shield=True):
                    await asyncio.gather(group, *tasks, return_exceptions=True)
            finally:
                # A second direct Task.cancel() can still interrupt the drain.
                for job in pending:
                    if job.state == "waiting":
                        job.state = "unsent"


async def main() -> None:
    jobs = [Job("first", 6, 16), Job("second", 12, 16), Job("too big", 40, 16)]
    sends = 0

    def reply(request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1:
            # Another client used some of this pool's capacity.
            return httpx2.Response(
                429, headers={"x-ratelimit-reset-tokens": "80ms"}, json={"error": {"code": "rate_limit_exceeded"}}
            )
        text = json.loads(request.content)["input"]
        message = {
            "id": "msg_synthetic",
            "type": "message",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": []}],
        }
        return httpx2.Response(200, json={"status": "completed", "output": [message]})

    async with AsyncOpenAI(
        api_key="synthetic",
        base_url="https://queue.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(reply), trust_env=False),
    ) as client:
        pool = Pool(requests=2, tokens=40, window=0.05)
        await pool.run(client, "synthetic", jobs, timeout=5)
    received = sum(
        j.state == "completed" and j.response is not None and j.response.output_text == j.prompt for j in jobs
    )
    print(
        f"{len(jobs)} starts, {sends} sends, {received} text results, {sum(j.state == 'blocked' for j in jobs)} blocked"
    )


if __name__ == "__main__":
    asyncio.run(main())
