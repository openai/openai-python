"""Queue replay-safe text requests on Flex. Use Responses or set api="chat" for Chat Completions."""

from __future__ import annotations

import json
import math
import time
import heapq
import random
import asyncio
from typing import Literal
from datetime import datetime, timezone
from dataclasses import field, dataclass
from email.utils import parsedate_to_datetime

import anyio
import httpx2

from openai import APIError, AsyncOpenAI, APIStatusError
from openai.types.chat import ChatCompletion, ChatCompletionMessage
from openai.types.responses import Response
from openai.types.chat.chat_completion import Choice

CAPACITY = {(429, "flex_unavailable"), (503, "server_is_overloaded")}
BILLING = {
    "billing_not_active",
    "credit_balance_exhausted",
    "organization_spend_limit_exceeded",
    "project_spend_limit_exceeded",
    "api_key_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
}


@dataclass
class Result:
    state: str = "deferred"
    # Count SDK calls. A credential refresh or transport retry can send an extra HTTP request.
    attempts: int = 0
    response: Response | None = field(default=None, repr=False)
    error: APIError | asyncio.TimeoutError | json.JSONDecodeError | UnicodeDecodeError | None = field(
        default=None, repr=False
    )
    chat_completion: ChatCompletion | None = field(default=None, repr=False)


def _fixed_profile(client: AsyncOpenAI, reply: httpx2.Response, organization_name: str | None, route: str) -> bool:
    # A supplier can rotate keys or return a denial from its own credential service.
    if (
        not client.api_key
        or client._api_key_provider is not None
        or client._provider is not None
        or client.workload_identity is not None
        or client._client.auth is not None
        or any(client._client.event_hooks.values())
        or any(h.lower() in ("authorization", "host") for h in (*client._custom_headers, *client._client.headers))
        or str(client.base_url) != "https://api.openai.com/v1/"
        or reply.request.method != "POST"
        or str(reply.request.url.copy_with(query=None)) != f"https://api.openai.com/v1/{route}"
        or reply.history
    ):
        return False
    org, project = client.organization, client.project
    if reply.headers.get("openai-organization", org) != org:
        # A name alone is ambiguous. Require both sent IDs and the exact project echo.
        return (
            all(v and v.isprintable() and v == v.strip() for v in (org, project, organization_name))
            and reply.request.headers.get_list("openai-organization") == [org]
            and reply.request.headers.get_list("openai-project") == [project]
            and reply.headers.get_list("openai-organization") == [organization_name]
            and reply.headers.get_list("openai-project") == [project]
        )
    for name, expected in (("openai-organization", org), ("openai-project", project)):
        if reply.request.headers.get(name) != expected or reply.headers.get(name, expected) != expected:
            return False
    return True


def delay(error: APIStatusError, attempt: int) -> float:
    headers = error.response.headers
    for field_name, scale in (("retry-after-ms", 0.001), ("retry-after", 1.0)):
        value = headers.get(field_name)
        if value is None:
            continue
        try:
            seconds = float(value) * scale
        except ValueError:
            if field_name != "retry-after":
                continue
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    # HTTP asctime dates use UTC and pad a one-digit day with a space or zero.
                    asctime = time.asctime(retry_at.timetuple())
                    if len(asctime) != 24 or value.strip(" \t") not in (asctime, asctime.replace("  ", " 0", 1)):
                        continue
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                seconds = max(0, (retry_at - datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError, OverflowError):
                continue
        if seconds == math.inf and all(char in "0123456789.+-eE" for char in value.strip(" \t")):
            # Numeric overflow exceeds any finite budget. Ignore invalid hints such as literal infinity.
            return math.inf
        if math.isfinite(seconds) and seconds >= 0:
            return seconds + random.uniform(0, 0.05)
    ceiling = min(8, 0.5 * 2 ** min(attempt - 1, 4))
    return random.uniform(ceiling / 2, ceiling)


def _chat_state(reply: ChatCompletion) -> str:
    if not isinstance(reply.id, str) or not reply.id or getattr(reply, "error", None) is not None:
        return "unknown"
    if not isinstance(reply.choices, list) or len(reply.choices) != 1:
        return "unknown"
    choice = reply.choices[0]
    if not isinstance(choice, Choice) or choice.index != 0 or not isinstance(choice.message, ChatCompletionMessage):
        return "unknown"
    if choice.finish_reason in ("length", "content_filter"):
        return "failed"
    message = choice.message
    if (
        choice.finish_reason == "stop"
        and message.role == "assistant"
        and any(isinstance(part, str) and part for part in (message.content, message.refusal))
    ):
        return "completed"
    return "unknown"


async def run_flex(
    client: AsyncOpenAI,
    model: str,
    inputs: list[str],
    *,
    api: Literal["responses", "chat"] = "responses",
    max_attempts: int = 3,
    budget_seconds: float = 60,
    progress: list[Result] | None = None,
    verified_funding: bool = False,
    verified_organization_name: str | None = None,
) -> list[Result]:
    """Use one client, API, model and time budget. No price-tier fallback.

    Set api="chat" for Chat Completions. Read result.chat_completion instead of result.response.
    A five-minute wait and another call need more than the default 60-second budget.
    A funding or spend-limit stop can pause this run only with a fixed key and matching route.
    If the API returns a name instead of an ID, pass verified_organization_name
    only after verifying the name for the client's organization and project IDs.
    For credit or inactive billing, set verified_funding=True only if you've
    verified every job uses the same payer and funding source throughout the run.
    Otherwise the next job may send and get its own denial. Check the error code
    privately. See https://developers.openai.com/api/docs/guides/rate-limits#handle-a-429-after-sdk-retries
    If you reschedule a deferred job, keep its original deadline, earliest retry time, and remaining attempts.
    """
    if api not in ("responses", "chat"):
        raise ValueError("api must be 'responses' or 'chat'")
    route = "chat/completions" if api == "chat" else "responses"
    result_fields = ("id", "output", "usage", "choices") if api == "chat" else ("id", "output", "usage")
    if type(max_attempts) is not int or max_attempts < 1:
        raise ValueError("max_attempts must be a positive integer")
    if not math.isfinite(budget_seconds) or budget_seconds <= 0:
        raise ValueError("budget_seconds must be finite and positive")
    if not model or not all(isinstance(text, str) and text for text in inputs):
        raise ValueError("Supply a model and nonempty text inputs")
    clock = asyncio.get_running_loop().time
    start = clock()
    deadline = start + budget_seconds
    pending = [(start, i) for i in range(len(inputs))]
    # Keep completed jobs visible to the caller even if the queue is cancelled.
    results = progress if progress is not None else []
    if results:
        raise ValueError("Pass a new, empty progress list for each queue")
    results.extend(Result() for _ in inputs)
    observer = getattr(client, "_on_call_finished", None)
    if observer is None:
        sdk = client.with_options(max_retries=0)
    else:
        # Older SDKs have no observers. On newer ones, record the reply before
        # awaiting the callback by capturing its event on this client copy.
        from openai import CallFinishedEvent, _retry

        events: list[CallFinishedEvent] = []
        sdk = client.with_options(max_retries=0, on_call_finished=events.append)
    stopping = False

    async def send(text: str, result: Result) -> None:
        # The event loop may start this task after the queue deadline.
        if clock() >= deadline:
            return
        result.attempts += 1
        # Until we receive a response, cancellation leaves the outcome unknown.
        result.state = "unknown"
        result.error = None
        # Record the outcome here. Cancellation can interrupt the queue's wait
        # even after this task has finished.
        try:
            if api == "chat":
                response = await sdk.chat.completions.create(
                    model=model, messages=[{"role": "user", "content": text}], service_tier="flex", store=False
                )
            else:
                response = await sdk.responses.create(model=model, input=text, service_tier="flex", store=False)
        except APIStatusError as error:
            result.error = error
            directives = error.response.headers.get_list("x-should-retry")
            if (
                error.status_code == 429
                and error.code in BILLING
                and (api == "chat" or error.code != "organization_usage_limit_exceeded")
            ):
                # The nested error alone omits evidence that a response may exist.
                try:
                    body = error.response.json()
                except ValueError:
                    body = None
                expected = "billing_not_active" if error.code == "billing_not_active" else "insufficient_quota"
                if (
                    not isinstance(body, dict)
                    or any(body.get(key) is not None for key in result_fields)
                    or error.type not in (None, expected)
                ):
                    raise  # Keep the original error and unknown outcome. Don't pause or replay.
                funding = error.code in ("billing_not_active", "credit_balance_exhausted")
                if directives == ["false"] and (
                    (funding and verified_funding is not True)
                    or not _fixed_profile(sdk, error.response, verified_organization_name, route)
                ):
                    result.state = "failed"
                    raise
            if directives == ["false"] and error.status_code == 429 and error.code in BILLING:
                result.state = "paused"
                # Jobs that spent their last attempt are no longer in the heap.
                for other in results:
                    if other.state == "deferred":
                        other.state = "paused"
            elif (error.status_code, error.code) in CAPACITY:
                # error.body can omit result fields outside the nested error.
                reply = json.loads(error.response.text.strip())
                if error.type == "insufficient_quota" or any(reply.get(key) is not None for key in result_fields):
                    result.state = "unknown"
                elif len(directives) > 1 or any(
                    "," in value or value.strip().lower() == "false" for value in directives
                ):
                    result.state = "failed"
                else:
                    # A missing or unrecognized directive doesn't veto a known capacity retry.
                    result.state = "deferred"
            else:
                result.state = "failed"
            raise
        except (APIError, asyncio.TimeoutError) as error:
            result.error = error
            raise
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            result.error = error
        else:
            # A custom transport can return a reply during deadline cleanup.
            result.error = None
            if api == "chat":
                if isinstance(response, ChatCompletion):
                    result.chat_completion = response
                    result.state = _chat_state(response)
                return
            if not isinstance(response, Response):
                return
            result.response = response
            if response.status is None:
                return
            complete = response.status == "completed" and response.error is None and response.incomplete_details is None
            result.state = "completed" if complete else "failed"
        finally:
            if observer is not None and events:
                # During cleanup the queue can no longer interrupt a slow callback.
                with anyio.move_on_after(0 if stopping else None):
                    await _retry.notify_async(observer, events.pop())

    while pending:
        ready, i = heapq.heappop(pending)
        if ready >= deadline:
            break
        if ready > clock():
            await asyncio.sleep(max(0, ready - clock()))
        remaining = deadline - clock()
        if remaining <= 0:
            break
        result = results[i]
        task = asyncio.create_task(send(inputs[i], result))
        try:
            done, _ = await asyncio.wait({task}, timeout=remaining)
            if not done:
                if result.state == "unknown" and result.error is None:
                    result.error = asyncio.TimeoutError("Queue deadline expired during a send")
                break
            task.result()
        except (APIError, asyncio.TimeoutError) as error:
            if result.state == "paused":
                break
            if result.state == "deferred" and isinstance(error, APIStatusError) and result.attempts < max_attempts:
                heapq.heappush(pending, (clock() + delay(error, result.attempts), i))
        finally:
            if not task.done():
                stopping = True
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    return results


async def main() -> None:
    """Run synthetic requests in memory without credentials or network access."""
    counts: dict[str, int] = {}

    def respond(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        job = body["input"]
        counts[job] = counts.get(job, 0) + 1
        if job == "wait" and counts[job] == 1:
            return httpx2.Response(
                429,
                headers={"retry-after-ms": "1"},
                json={"error": {"code": "flex_unavailable", "message": "Synthetic capacity denial"}},
            )
        return httpx2.Response(
            200,
            json={
                "id": "resp_synthetic",
                "object": "response",
                "created_at": 0,
                "model": "synthetic-model",
                "status": "completed",
                "output": [],
            },
        )

    async with AsyncOpenAI(
        api_key="synthetic-key-not-a-credential",
        base_url="https://synthetic.invalid/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(respond)),
    ) as client:
        results = await run_flex(client, "synthetic-model", ["wait", "ready"])
    for index, result in enumerate(results):
        print(f"job={index} state={result.state} attempts={result.attempts}")


if __name__ == "__main__":
    asyncio.run(main())
