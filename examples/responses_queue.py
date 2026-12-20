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
from dataclasses import field, replace, dataclass
from collections.abc import Callable

import anyio
import httpx2

from openai import AsyncOpenAI, OpenAIError, RateLimitError, CallFinishedEvent, _retry
from examples import embedding_queue as shared
from openai.types.responses import Response
from examples.embedding_queue import Budget, duration, throttle_veto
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
    billing: shared.BillingState | None = field(default=None, init=False, repr=False)
    _denial: tuple[shared.BillingState, str] | None = field(default=None, init=False, repr=False)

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


def retry_delay(headers: httpx2.Headers, attempt: int, *, vetoed: bool = False) -> float:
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
    return reset if reset or vetoed else 0.5 * 2 ** min(attempt - 1, 4)


@dataclass
class Pool:
    """To share billing stops, pass run() a verified Profile for its fixed client.

    Follow SharedBilling's routing and alias rules in embedding_queue.py.
    Set payer only if you verified the payer and funding source for every
    job. Share this Pool and pass a profile on each submission in one event
    loop. Without a matching scope, other jobs can still get denials.

    A matching billing 429 with x-should-retry: false pauses that scope.
    Unsent jobs stay unsent. Inspect job.billing.path privately. With no
    retry hints, job.billing can be a snapshot with no pause code. Check
    job.error and independently verify the issue still affects every job on
    that path. Only then call pool.confirm_billing_issue(job,
    before=job.billing, code=verified_code) to get the pause.

    Read before = pool.snapshot(profile)[pause.scope.kind] before verifying
    a balance or cap change. If pool.confirm_change(before) fails, verify
    again. Or call run() with probe=pause, one unsent job and a timeout.
    That attempt can cost money. Only matching final text clears the hold.
    Submit the remaining unsent jobs again. Keep the original jobs.
    Rejected, completed and unknown jobs are never resubmitted by run().
    """

    requests: int
    tokens: int
    window: float = 60
    used: Budget = field(default_factory=Budget, init=False)
    _billing: dict[str, shared.BillingState] = field(default_factory=dict, init=False, repr=False)

    def snapshot(self, profile: shared.Profile) -> dict[str, shared.BillingState]:
        profile._check_shared()
        return {
            state.scope.kind: self._billing.setdefault(state._id, state)
            for state in shared.BillingState.for_profile(profile)
        }

    def confirm_change(self, before: shared.BillingState) -> bool:
        """Verify the change for this exact path first. Old and other pools' snapshots can't clear it."""
        if self._billing.get(before._id) is not before:
            return False
        self._billing[before._id] = replace(before, generation=before.generation + 1, code=None, probed=False)
        return True

    def confirm_billing_issue(self, job: Job, *, before: shared.BillingState, code: str) -> shared.BillingState | None:
        """Call only after verifying the denied scope, code and current billing issue."""
        if (
            job.state != "rejected"
            or job._denial is None
            or job._denial[0] is not before
            or job._denial[1] != code
            or self._billing.get(before._id) is not before
        ):
            return None
        pause = replace(before, generation=before.generation + 1, code=code)
        self._billing[before._id] = job.billing = pause
        shared.show_billing_notice(code)
        return pause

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
        self,
        client: AsyncOpenAI,
        model: str,
        jobs: list[Job],
        *,
        timeout: float,
        workers: int = 3,
        attempts: int = 3,
        profile: shared.Profile | None = None,
        probe: shared.BillingState | None = None,
    ) -> None:
        if min(self.requests, self.tokens, workers, attempts) < 1 or not 0 < self.window < math.inf:
            raise ValueError("Use positive limits, workers and attempts and a finite positive window")
        if not 0 < timeout < math.inf:
            raise ValueError("Set a finite positive deadline for this submission")
        if profile is not None:
            if profile.client is not client:
                raise ValueError("Use the verified profile's client")
            profile._check_shared()
        if probe is not None:
            if not profile or len(jobs) != 1 or not probe.code:
                raise ValueError("Use one unsent job, its profile and an active pause for a probe")
            attempts = 1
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
                job.billing = None
                pending.append(job)

        async def worker() -> None:
            events: list[CallFinishedEvent] = []
            sdk = client.with_options(max_retries=0, on_call_finished=events.append if observer is not None else None)
            dispatch: dict[str, shared.BillingState] = {}

            def stopped() -> bool:
                if signal.done() or profile is None:
                    return signal.done()
                profile._check_shared(sdk)
                dispatch.update(self.snapshot(profile))
                for state in dispatch.values():
                    if state.code and (state is not probe or state.probed):
                        for waiting in pending:
                            waiting.billing = state
                        return True
                return probe is not None and dispatch.get(probe.scope.kind) is not probe

            def matches(reply: httpx2.Response) -> bool:
                if profile is None:
                    return False
                try:
                    profile._check_shared(sdk)
                except ValueError:
                    return False
                return profile._matches(reply, endpoint="responses")

            while pending:
                # Let the caller cancel on a reply before we charge the next job.
                await asyncio.sleep(0)
                job = await self.reserve(pending, end, stopped)
                if job is None:
                    return
                # No await between the last scope check, the budget charge and the probe claim.
                if probe is not None:
                    self._billing[probe._id] = dispatch[probe.scope.kind] = replace(probe, probed=True)
                job.attempts += 1
                job.state, job.error, job.billing = "unknown", None, None
                try:
                    # Receive the reply in this task so cancellation can't race a finished child task.
                    with anyio.fail_after(end - clock()):
                        reply = await sdk.responses.with_raw_response.create(
                            model=model, input=job.prompt, max_output_tokens=job.max_output_tokens, store=False
                        )
                except RateLimitError as error:
                    job.error = error
                    code = str(error.code)
                    kind = shared._CONFIRMABLE_SCOPES.get(code)
                    if kind is None and error.code != "rate_limit_exceeded":
                        job.state = "rejected"
                        continue
                    # error.body can omit evidence of a result outside the nested error.
                    # Keep a conflicting or unreadable reply unknown. Don't delay peers.
                    try:
                        denial = error.response.json()
                    except ValueError:
                        continue
                    if not isinstance(denial, dict) or any(
                        denial.get(key) is not None for key in ("id", "output", "usage")
                    ):
                        continue
                    if kind is not None:
                        expected = "billing_not_active" if code == "billing_not_active" else "insufficient_quota"
                        if error.type not in (None, expected):
                            continue
                        job.state = "rejected"
                        before = dispatch.get(kind)
                        if before and matches(error.response):
                            hints = error.response.headers
                            stop = hints.get_list("x-should-retry") == ["false"]
                            if stop or not any(h in hints for h in ("x-should-retry", "retry-after", "retry-after-ms")):
                                job.billing = before
                                job._denial = before, code
                                if stop:
                                    self.confirm_billing_issue(job, before=before, code=code)
                        continue
                    if error.type == "insufficient_quota":
                        continue
                    job.state = "rejected"
                    headers = error.response.headers
                    vetoed = throttle_veto(headers)
                    delay = retry_delay(headers, job.attempts, vetoed=vetoed)
                    if vetoed and not delay:
                        continue
                    # A server wait still applies to peers when this job can't retry.
                    delay += random.uniform(0, 0.01)
                    self.used.blocked_until = max(self.used.blocked_until, clock() + delay)
                    if not vetoed and job.attempts < attempts:
                        pending.append(job)
                except (OpenAIError, TimeoutError) as error:
                    job.error = error
                else:
                    try:
                        body = reply.http_response.json()
                        if isinstance(body, dict):
                            job.receive(reply.parse(to=Response), body)
                            if probe is not None and job.state == "completed" and matches(reply.http_response):
                                self.confirm_change(dispatch[probe.scope.kind])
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
