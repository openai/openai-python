"""Track stream lifecycle separately from the HTTP call summary.

Set OPENAI_API_KEY and OPENAI_MODEL, then run python examples/stream_outcomes.py.
Set the stop event from your application's stop button. Cancellation closes even
an idle stream. The reader disables retries for this call. EOF alone does not
prove completion.
"""

import os
import asyncio
from typing import Literal
from dataclasses import dataclass

import httpx2

from openai import APIError, AsyncOpenAI, APITimeoutError, APIConnectionError


@dataclass(frozen=True)
class StreamOutcome:
    kind: Literal["completed", "user_stop", "timeout", "disconnect", "failed"]
    # Keep this structured value for policy decisions, never print raw errors.
    code: str | None = None


async def consume(client: AsyncOpenAI, *, model: str, stop: asyncio.Event) -> StreamOutcome:
    response: httpx2.Response | None = None

    def interrupted(kind: Literal["disconnect", "timeout"]) -> StreamOutcome:
        # A requested stop can race with EOF or a transport failure.
        return StreamOutcome("user_stop" if stop.is_set() else kind)

    async def read() -> StreamOutcome:
        nonlocal response
        if stop.is_set():
            return StreamOutcome("user_stop")
        sdk = client.with_options(max_retries=0)
        terminal: StreamOutcome | None = None
        try:
            async with await sdk.responses.create(model=model, input="Say hello.", stream=True) as stream:
                response = stream.response
                async for event in stream:
                    if event.type == "error":
                        terminal = StreamOutcome("failed", event.code)
                    elif event.type == "response.completed":
                        terminal = StreamOutcome("completed")
                    elif event.type == "response.failed":
                        error = event.response.error
                        terminal = StreamOutcome("failed", error.code if error else None)
                    elif event.type == "response.incomplete":
                        terminal = StreamOutcome("failed")
                    if terminal is not None:
                        return terminal
                return interrupted("disconnect")
        except UnicodeDecodeError as error:
            # EOF can cut the final event in the middle of a UTF-8 character.
            if (
                response is not None
                and error.encoding == "utf-8"
                and error.reason == "unexpected end of data"
                and error.end == len(error.object)
            ):
                return interrupted("disconnect")
            raise
        except (APIConnectionError, httpx2.TransportError) as exc:
            if terminal is not None:
                return terminal
            # Both the iterator and the context manager can wrap socket
            # failures while closing the stream after a nested API error.
            prior = exc.__context__
            seen = {id(exc)}
            while isinstance(prior, (httpx2.TransportError, OSError)) and id(prior) not in seen:
                seen.add(id(prior))
                prior = prior.__context__
            # The SDK redacts headers on a copy of the original request.
            # Match the request stream so we ignore unrelated errors.
            if (
                response is not None
                and isinstance(prior, APIError)
                and not isinstance(prior, APIConnectionError)
                and prior.request.stream is response.request.stream
            ):
                return StreamOutcome("failed", prior.code)
            if isinstance(exc, (APITimeoutError, httpx2.TimeoutException)):
                return interrupted("timeout")
            return interrupted("disconnect")
        except APIError as error:
            return StreamOutcome("failed", error.code)

    reading = asyncio.create_task(read())
    stopping = asyncio.create_task(stop.wait())
    try:
        done, _ = await asyncio.wait((reading, stopping), return_when=asyncio.FIRST_COMPLETED)
        # The SDK closes the response before raising a nested stream error.
        # Let that cleanup finish so a late stop cannot hide a billing denial.
        if reading in done or (response is not None and response.is_closed):
            return await reading
        return StreamOutcome("user_stop")
    finally:
        # Also clean up when the caller cancels this coroutine. Await cancellation
        # so no upstream read or stop-wait task outlives this call.
        reading.cancel()
        stopping.cancel()
        await asyncio.gather(reading, stopping, return_exceptions=True)


async def main() -> None:
    async with AsyncOpenAI() as client:
        result = await consume(client, model=os.environ["OPENAI_MODEL"], stop=asyncio.Event())
        print(result.kind)  # Never print the raw event, exception, or error code.


if __name__ == "__main__":
    asyncio.run(main())
