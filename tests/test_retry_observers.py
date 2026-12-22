from __future__ import annotations

import io
import json
import time
import zlib
import asyncio
import inspect
import threading
import contextlib
import email.utils
import email.parser
import email.policy
import collections.abc
import concurrent.futures
from typing import Any, Callable, get_args, get_type_hints
from functools import wraps
from dataclasses import FrozenInstanceError
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from unittest.mock import patch
from collections.abc import Iterator, AsyncIterator
from typing_extensions import override

import anyio
import httpx2
import pytest

from openai import (
    OpenAI,
    RetryEvent,
    AsyncOpenAI,
    OpenAIError,
    APIStatusError,
    RateLimitError,
    APITimeoutError,
    CallFinishedEvent,
    APIConnectionError,
)
from openai.lib import rate_limit_retry_budget
from openai.auth import WorkloadIdentity, WorkloadIdentityAuth, x509_workload_identity
from openai._compat import PYDANTIC_V1

BASE_URL = "https://retry.test/v1"


def client_for(is_async: bool, handler: Callable[[httpx2.Request], httpx2.Response]) -> OpenAI | AsyncOpenAI:
    transport = httpx2.MockTransport(handler)
    if is_async:
        return AsyncOpenAI(
            api_key="synthetic-key",
            base_url=BASE_URL,
            http_client=httpx2.AsyncClient(transport=transport, trust_env=False),
        )
    return OpenAI(
        api_key="synthetic-key", base_url=BASE_URL, http_client=httpx2.Client(transport=transport, trust_env=False)
    )


async def send(client: OpenAI | AsyncOpenAI) -> object:
    if isinstance(client, AsyncOpenAI):
        return await client.get("/private-path", cast_to=object)
    return client.get("/private-path", cast_to=object)


async def close(client: OpenAI | AsyncOpenAI) -> None:
    if isinstance(client, AsyncOpenAI):
        await client.close()
    else:
        client.close()


def test_public_event_type_hints() -> None:
    retry = get_type_hints(RetryEvent)
    assert "timeout" in get_args(retry["reason"])
    assert "backoff" in get_args(retry["delay_source"])
    assert "cancelled" in get_args(get_type_hints(CallFinishedEvent)["stop_reason"])


@pytest.mark.skipif(PYDANTIC_V1, reason="TypeAdapter requires Pydantic 2")
@pytest.mark.parametrize("is_async", [False, True])
async def test_event_callbacks_can_record_json(is_async: bool) -> None:
    from pydantic import TypeAdapter

    records: list[bytes] = []
    responses = iter([httpx2.Response(429, headers={"retry-after-ms": "1"}), httpx2.Response(200, json={})])
    client = client_for(is_async, lambda _: next(responses))
    try:
        observed = client.with_options(
            on_retry=lambda event: records.append(TypeAdapter(RetryEvent).dump_json(event)),
            on_call_finished=lambda event: records.append(TypeAdapter(CallFinishedEvent).dump_json(event)),
        )
        await send(observed)
    finally:
        await close(client)

    retry, finished = records
    assert TypeAdapter(RetryEvent).validate_json(retry).reason == "http"
    assert TypeAdapter(CallFinishedEvent).validate_json(finished).stop_reason == "success"


@pytest.mark.parametrize("is_async", [False, True])
async def test_waits_and_completion(is_async: bool) -> None:
    events: list[RetryEvent | CallFinishedEvent] = []
    requests: list[httpx2.Request] = []
    sequence: list[str] = []
    responses = iter(
        [
            httpx2.Response(429, headers={"x-request-id": "first", "retry-after-ms": "1", "retry-after": "10"}),
            httpx2.Response(503, headers={"x-request-id": "second", "retry-after": "0.002"}),
            httpx2.Response(200, json={"private": True}, headers={"x-request-id": "last"}),
        ]
    )

    def handler(request: httpx2.Request) -> httpx2.Response:
        sequence.append("send")
        requests.append(request)
        return next(responses)

    def capture(event: RetryEvent | CallFinishedEvent) -> None:
        sequence.append("retry" if isinstance(event, RetryEvent) else "finished")
        events.append(event)
        raise ValueError("observer failed")

    async def capture_async(event: RetryEvent | CallFinishedEvent) -> None:
        await asyncio.sleep(0)
        capture(event)

    client = client_for(is_async, handler)
    try:
        if isinstance(client, AsyncOpenAI):
            observed = client.with_options(on_retry=capture_async, on_call_finished=capture_async)
        else:
            observed = client.with_options(on_retry=capture, on_call_finished=capture)
        assert await send(observed.copy()) == {"private": True}
    finally:
        await close(client)

    assert sequence == ["send", "retry", "send", "retry", "send", "finished"]
    first, second, final = events
    assert isinstance(first, RetryEvent) and isinstance(second, RetryEvent) and isinstance(final, CallFinishedEvent)
    assert first.call_id == second.call_id == final.call_id
    assert first.call_id and all(first.call_id not in str(request.headers) for request in requests)
    assert "private" not in repr(events) and "synthetic-key" not in repr(events)
    assert (first.status_code, first.request_id, first.reason) == (429, "first", "http")
    assert (first.attempt, first.next_attempt, first.max_attempts) == (1, 2, 3)
    assert (first.server_delay, first.planned_delay, first.delay_source) == (0.001, 0.001, "retry-after-ms")
    assert (second.status_code, second.request_id, second.attempt, second.next_attempt) == (503, "second", 2, 3)
    assert (second.server_delay, second.planned_delay, second.delay_source) == (0.002, 0.002, "retry-after")
    assert (final.status_code, final.request_id, final.outcome, final.stop_reason) == (
        200,
        "last",
        "success",
        "success",
    )
    assert (final.attempts_sent, final.retries_sent) == (3, 2)
    assert final.elapsed >= final.total_wait > 0
    for event in events:
        with pytest.raises(FrozenInstanceError):
            event.call_id = "changed"  # ty: ignore[invalid-assignment]


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    "headers, budget, reason",
    [
        ({"retry-after": "121"}, 2, "retry_delay_exceeded"),
        ({"x-should-retry": "true", "retry-after": "121"}, 2, "retry_delay_exceeded"),
        ({"x-should-retry": "false", "retry-after": "121"}, 2, "non_retryable"),
        ({"x-should-retry": "false", "retry-after-ms": "120001"}, 0, "non_retryable"),
        ({"x-should-retry": "false", "retry-after": "1e999"}, 2, "non_retryable"),
        ({"x-should-retry": "false"}, 2, "non_retryable"),
        ({"x-should-retry": "false"}, 0, "non_retryable"),
        ({"x-should-retry": "true"}, 0, "retries_exhausted"),
        ({}, 0, "retries_exhausted"),
    ],
)
async def test_no_retry(is_async: bool, headers: dict[str, str], budget: int, reason: str) -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    client = client_for(is_async, lambda _request: httpx2.Response(429, headers=headers))
    try:
        observed = client.with_options(on_retry=retries.append, on_call_finished=finished.append, max_retries=budget)
        with pytest.raises(RateLimitError):
            await send(observed)
    finally:
        await close(client)
    assert retries == []
    (summary,) = finished
    assert (summary.outcome, summary.stop_reason, summary.status_code) == ("error", reason, 429)
    assert (summary.attempts_sent, summary.retries_sent, summary.total_wait) == (1, 0, 0)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("temporary_first", [False, True])
async def test_pre_stream_retry_stop_preserves_final_billing_error(is_async: bool, temporary_first: bool) -> None:
    sends: list[str] = []
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []

    def reject(request: httpx2.Request) -> httpx2.Response:
        sends.append(request.headers["x-stainless-retry-count"])
        if temporary_first and len(sends) == 1:
            return httpx2.Response(429, headers={"retry-after-ms": "1", "x-request-id": "req_wait"})
        return httpx2.Response(
            429,
            json={"error": {"code": "credit_balance_exhausted", "type": "insufficient_quota", "message": "empty"}},
            headers={"x-should-retry": "false", "retry-after": "1", "x-request-id": "req_stop"},
        )

    client = client_for(is_async, reject)
    try:
        observed = client.with_options(on_retry=retries.append, on_call_finished=finished.append)
        with pytest.raises(RateLimitError) as raised:
            if isinstance(observed, AsyncOpenAI):
                await observed.responses.create(model="synthetic", input="test", stream=True)
            else:
                observed.responses.create(model="synthetic", input="test", stream=True)
    finally:
        await close(client)

    assert sends == (["0", "1"] if temporary_first else ["0"])
    assert (raised.value.code, raised.value.request_id) == ("credit_balance_exhausted", "req_stop")
    assert [event.request_id for event in retries] == (["req_wait"] if temporary_first else [])
    (summary,) = finished
    assert (summary.outcome, summary.stop_reason, summary.request_id) == ("error", "non_retryable", "req_stop")
    assert (summary.attempts_sent, summary.retries_sent) == (len(sends), len(retries))


@pytest.mark.parametrize("backend", ["asyncio", "trio"])
@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("delay, callback_time", [(90, 0), (4, 7), (9, 2), (None, 0), (None, 9.75)])
def test_rate_limit_respects_anyio_deadline(
    backend: str, explicit: bool, delay: int | None, callback_time: float
) -> None:
    async def run() -> None:
        sends = 0
        body = {"error": {"code": "rate_limit_exceeded", "message": "try later"}}
        retries: list[RetryEvent] = []
        finished: list[CallFinishedEvent] = []

        def handle(_: httpx2.Request) -> httpx2.Response:
            nonlocal sends
            sends += 1
            headers = {"x-request-id": "limited"}
            if delay is not None:
                headers["retry-after"] = str(delay)
            return httpx2.Response(
                429,
                headers=headers,
                stream=httpx2.ByteStream(json.dumps(body).encode()),
            )

        def on_retry(event: RetryEvent) -> None:
            retries.append(event)
            clock.return_value += callback_time

        client = client_for(True, handle)
        assert isinstance(client, AsyncOpenAI)
        async with client:
            observed = client.with_options(on_retry=on_retry, on_call_finished=finished.append)
            remaining = 0.01 if delay is None and not callback_time else 10
            with (
                rate_limit_retry_budget(310) if explicit else contextlib.nullcontext(),
                anyio.fail_after(10) as scope,
                patch("anyio.current_time", return_value=scope.deadline - remaining) as clock,
                patch("openai._base_client.random", return_value=0.8) as jitter,
                patch("anyio.sleep") as sleep,
                pytest.raises(RateLimitError) as exc,
            ):
                await observed.responses.create(model="synthetic", input="test", stream=True)

        assert sends == 1 and [r.planned_delay for r in retries] == ([delay or 0.4] if callback_time else [])
        if delay is None:
            jitter.assert_called_once_with()
        sleep.assert_not_called()
        assert (exc.value.status_code, exc.value.request_id, exc.value.code) == (429, "limited", "rate_limit_exceeded")
        assert exc.value.response.json() == body and exc.value.body == body["error"]
        (summary,) = finished
        assert (summary.outcome, summary.stop_reason) == ("error", "retry_delay_exceeded")
        assert (summary.status_code, summary.request_id) == (429, "limited")
        assert (summary.attempts_sent, summary.retries_sent, summary.total_wait) == (1, 0, 0)

    anyio.run(run, backend=backend)


@pytest.mark.parametrize("is_async, native", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    "read_time, callback_time, policy",
    [
        (2, 0, None),
        (2, 2, None),
        (0, 2, None),
        (0, 9, None),
        (9, 0, None),
        (10, 0, None),
        (9, 0, "delegate"),
        (9, 0, "longer"),
        (8, 0, "delegate"),
        (8, 0, "extend"),
        (8, 0, "extend-fits"),
    ],
)
async def test_retry_date_after_reading_rate_limit_body(
    is_async: bool, native: bool, stream: bool, read_time: int, callback_time: int, policy: str | None
) -> None:
    now = 1767225600.0
    seconds = 121 if native and read_time else 9
    date = email.utils.formatdate(now + seconds, usegmt=True)
    policy_time = 1 if read_time == 8 else 0
    expired = (read_time == 10 or policy in ("longer", "extend")) and not native

    def advance(seconds: float) -> None:
        nonlocal now
        now += seconds

    class SlowBody(httpx2.SyncByteStream, httpx2.AsyncByteStream):
        @override
        def __iter__(self) -> Iterator[bytes]:
            advance(read_time)
            yield b'{"error":{"code":"rate_limit_exceeded"}}'

        @override
        async def __aiter__(self) -> AsyncIterator[bytes]:
            for chunk in self:
                yield chunk

    responses = iter(
        [httpx2.Response(429, headers={"retry-after": date}, stream=SlowBody()), httpx2.Response(200, json={})]
    )
    events: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []

    def on_retry(event: RetryEvent) -> None:
        events.append(event)
        advance(callback_time)

    client = client_for(is_async, lambda _: next(responses)).with_options(
        on_retry=on_retry, on_call_finished=finished.append
    )
    default = client._calculate_retry_timeout

    def timeout(*args: Any) -> float:
        advance(policy_time)
        if policy == "longer":
            return 0.4
        return default(*args) + (0.4 if policy in ("extend", "extend-fits") else 0)

    try:
        with (
            patch.object(client, "_calculate_retry_timeout", side_effect=timeout)
            if policy
            else contextlib.nullcontext(),
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch("anyio.sleep" if is_async else "openai._base_client.time.sleep", side_effect=advance) as sleep,
        ):
            clock.monotonic.side_effect = clock.time.side_effect = lambda: now
            with (
                anyio.fail_after(130)
                if native
                else rate_limit_retry_budget(10 if policy in (None, "extend-fits") else 9.25),
                pytest.raises(RateLimitError) if expired else contextlib.nullcontext(),
            ):
                if not stream:
                    await send(client)
                elif isinstance(client, AsyncOpenAI):
                    async with client.models.with_streaming_response.list():
                        pass
                else:
                    with client.models.with_streaming_response.list():
                        pass
    finally:
        await close(client)
    (summary,) = finished
    if expired:
        sleep.assert_not_called()
        assert not events and summary.stop_reason == "retry_delay_exceeded" and summary.attempts_sent == 1
        return
    (event,) = events
    delay = seconds - read_time - policy_time
    if policy in ("extend", "extend-fits"):
        sleep.assert_called_once_with(delay + 0.4)
        assert (event.delay_source, event.server_delay, event.planned_delay) == ("backoff", delay, delay + 0.4)
        assert summary.attempts_sent == 2 and summary.elapsed == pytest.approx(seconds + 0.4)
        return
    sleep.assert_called_once_with(delay - callback_time)
    assert (event.delay_source, event.server_delay, event.planned_delay) == ("retry-after", delay, delay)
    assert (summary.attempts_sent, summary.total_wait, summary.elapsed) == (2, delay - callback_time, seconds)


@pytest.mark.parametrize(
    "mode, late", [("sync", False), ("async", False), ("anyio", False), ("sync", True), ("async", True)]
)
@pytest.mark.parametrize("trickle", [False, True])
async def test_streamed_rate_limit_releases_a_stalled_connection(mode: str, late: bool, trickle: bool) -> None:
    done = threading.Event()
    paths: list[str] = []
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            paths.append(self.path)
            if len(paths) > 1:
                self.send_response(200)
                self.send_header("X-Request-ID", "success")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(429)
            self.send_header("Retry-After-Ms", "invalid" if trickle else "25")
            self.send_header("X-Request-ID", "limited")
            self.send_header("Content-Length", "300")
            self.end_headers()
            self.close_connection = True
            with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                for _ in range(300):
                    self.wfile.write(b" ")
                    if done.wait(0.01 if trickle else 3):
                        break

    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
        patch("openai._base_client.time", wraps=time) as clock,
        patch("openai._base_client.random", return_value=0.8) as draw,
        contextlib.ExitStack() as stack,
    ):
        if trickle:
            # Hold the retry budget at 450 ms when the headers arrive without
            # making the HTTP peer or its read timeout depend on a fake clock.
            remaining = OpenAI._remaining_rate_limit_budget
            stack.enter_context(
                patch(
                    "openai._base_client.BaseClient._remaining_rate_limit_budget",
                    lambda sdk: min(remaining(sdk), 0.425 if retries else 0.450),
                )
            )
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}"
        limits = httpx2.Limits(max_connections=1)

        def on_retry(event: RetryEvent) -> None:
            retries.append(event)
            if late:
                clock.monotonic.return_value = time.monotonic() + 2

        try:
            if mode == "sync":
                http = httpx2.Client(timeout=2, trust_env=False, limits=limits)
                with OpenAI(
                    api_key="synthetic",
                    base_url=url,
                    http_client=http,
                    on_retry=on_retry,
                    on_call_finished=finished.append,
                ) as client:
                    with rate_limit_retry_budget(1.5), client.models.with_streaming_response.list() as result:
                        assert not late and result.status_code == 200
            else:
                async_http = httpx2.AsyncClient(timeout=2, trust_env=False, limits=limits)
                async with AsyncOpenAI(
                    api_key="synthetic",
                    base_url=url,
                    http_client=async_http,
                    on_retry=on_retry,
                    on_call_finished=finished.append,
                ) as async_client:
                    with anyio.fail_after(1.5) if mode == "anyio" else rate_limit_retry_budget(1.5):
                        async with async_client.models.with_streaming_response.list() as async_result:
                            assert not late and async_result.status_code == 200
        except RateLimitError as error:
            assert late and (error.status_code, error.request_id, error.body) == (429, "limited", None)
        finally:
            done.set()
            server.shutdown()
            thread.join()
    assert paths == ["/models"] * (1 if late else 2)
    (retry,) = retries
    (end,) = finished
    assert (retry.status_code, retry.request_id, retry.reason) == (429, "limited", "http")
    if trickle:
        draw.assert_called_once()
        assert (retry.delay_source, retry.planned_delay, retry.server_delay) == ("backoff", 0.4, None)
    else:
        draw.assert_not_called()
        assert retry.planned_delay == 0.025
    assert end.call_id == retry.call_id
    if late:
        assert (end.stop_reason, end.attempts_sent, end.request_id, end.total_wait) == (
            "retry_delay_exceeded",
            1,
            "limited",
            0,
        )
    else:
        assert (end.outcome, end.attempts_sent, end.request_id) == ("success", 2, "success")


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    "outcome",
    [
        "late",
        "single",
        "recover",
        "terminal",
        "buffered",
        "larger",
        "disabled",
        "disabled-delegated",
        "terminal-delegated",
        "disabled-eligibility",
        "terminal-eligibility",
        "unfit",
    ],
)
async def test_large_rate_limit_body_before_stream_retry(is_async: bool, outcome: str) -> None:
    outcome, _, override_kind = outcome.partition("-")
    # A small compressed stream expands into a parseable JSON prefix and
    # several MiB of trailing whitespace. Measure the optional read only.
    encoder = zlib.compressobj(wbits=31)
    chunks = [encoder.compress(b'{"error":{"code":"rate_limit_exceeded"}}')]
    for _ in range(8):
        chunk = encoder.compress(b" " * (1 << 20))
        chunks.append(chunk if outcome == "single" else chunk + encoder.flush(zlib.Z_SYNC_FLUSH))
    chunks.append(encoder.flush())
    if outcome == "single":
        # Corrupt the trailing checksum. Inflating the entire chunk in one
        # operation would raise before the SDK could enforce the allowance.
        compressed = bytearray(b"".join(chunks))
        compressed[-8] ^= 1
        chunks = [bytes(compressed)]
        with pytest.raises(zlib.error):
            zlib.decompress(chunks[0], wbits=31)
    yielded = 0

    class Body(httpx2.SyncByteStream, httpx2.AsyncByteStream):
        @override
        def __iter__(self) -> Iterator[bytes]:
            nonlocal yielded
            for chunk in chunks:
                yielded += 1
                yield chunk

        @override
        async def __aiter__(self) -> AsyncIterator[bytes]:
            for chunk in self:
                yield chunk

    headers = {
        "retry-after-ms": "1",
        "content-encoding": "gzip",
        "content-length": str(sum(map(len, chunks))),
        "x-request-id": "limited",
    }
    if outcome == "terminal" and override_kind != "eligibility":
        headers["x-should-retry"] = "false"
    limited = httpx2.Response(429, headers=headers, stream=Body())
    if outcome == "buffered":
        limited.read()
    responses = iter([limited, httpx2.Response(200, headers={"x-request-id": "ok"}, json={})])
    finished: list[CallFinishedEvent] = []
    retries: list[RetryEvent] = []

    def on_retry(event: RetryEvent) -> None:
        retries.append(event)
        if outcome != "recover":
            clock.monotonic.return_value = 11

    client = client_for(is_async, lambda _: next(responses)).with_options(
        on_retry=on_retry, on_call_finished=finished.append
    )
    try:
        with (
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch.object(client, "_calculate_retry_timeout", wraps=client._calculate_retry_timeout)
            if override_kind == "delegated" or outcome == "unfit"
            else contextlib.nullcontext() as policy,
            patch.object(client, "_should_retry", wraps=client._should_retry)
            if override_kind == "eligibility"
            else contextlib.nullcontext() as eligibility,
        ):
            clock.monotonic.return_value = 0
            if policy is not None and outcome == "unfit":
                policy.return_value = 11
            if eligibility is not None and outcome == "terminal":
                eligibility.return_value = False
            with (
                rate_limit_retry_budget(
                    10, max_saved_error_bytes=0 if outcome in ("disabled", "terminal", "buffered", "unfit") else None
                ),
                rate_limit_retry_budget(10, max_saved_error_bytes=9 << 20)
                if outcome in ("larger", "disabled")
                else contextlib.nullcontext(),
                contextlib.nullcontext() if outcome == "recover" else pytest.raises(RateLimitError) as caught,
            ):
                # Exiting a stricter inner scope must restore the outer allowance.
                with rate_limit_retry_budget(1, max_saved_error_bytes=0):
                    pass
                if isinstance(client, AsyncOpenAI):
                    async with client.models.with_streaming_response.list():
                        pass
                else:
                    with client.models.with_streaming_response.list():
                        pass
    finally:
        await close(client)
    (summary,) = finished
    assert limited.is_closed and len(retries) == (0 if outcome in ("terminal", "unfit") else 1)
    if policy is not None:
        assert policy.call_count == (0 if outcome == "terminal" else 1)
    if eligibility is not None:
        eligibility.assert_called_once_with(limited)
    if outcome in ("late", "recover"):
        assert yielded < len(chunks)
    if outcome == "single":
        assert yielded == 1 and retries[0].reason == "http"
    if outcome == "disabled":
        assert yielded == 0
    if outcome == "recover":
        assert (summary.attempts_sent, summary.request_id) == (2, "ok")
    else:
        assert (summary.attempts_sent, summary.status_code, summary.request_id) == (1, 429, "limited")
        assert caught is not None and caught.value.request_id == "limited"
        if outcome in ("late", "single", "disabled"):
            assert caught.value.body is None and caught.value.code is None
        else:
            assert caught.value.code == "rate_limit_exceeded"
            assert caught.value.response.content == b'{"error":{"code":"rate_limit_exceeded"}}' + b" " * (8 << 20)


@pytest.mark.parametrize("is_async", [False, True])
async def test_streamed_rate_limit_policy_error_does_not_cause_another_send(is_async: bool) -> None:
    limited = httpx2.Response(
        429, headers={"retry-after-ms": "1", "x-request-id": "limited"}, stream=httpx2.ByteStream(b"")
    )
    responses = iter([limited, httpx2.Response(200, json={})])
    finished: list[CallFinishedEvent] = []
    client = client_for(is_async, lambda _: next(responses)).with_options(on_call_finished=finished.append)
    error = httpx2.ConnectError("policy failed")
    try:
        with (
            rate_limit_retry_budget(10),
            patch.object(client, "_calculate_retry_timeout", side_effect=[error, 0.001]),
            pytest.raises(httpx2.ConnectError) as caught,
        ):
            if isinstance(client, AsyncOpenAI):
                async with client.models.with_streaming_response.list():
                    pass
            else:
                with client.models.with_streaming_response.list():
                    pass
    finally:
        await close(client)
    (summary,) = finished
    assert limited.is_closed and caught.value is error
    assert (summary.attempts_sent, summary.status_code, summary.request_id) == (1, 429, "limited")


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("expire", [False, True])
async def test_rate_limit_budget_with_incomplete_body(is_async: bool, stream: bool, expire: bool) -> None:
    error = httpx2.ReadTimeout("incomplete")
    body = _InterruptedBody(error)
    responses = iter(
        [
            httpx2.Response(429, headers={"retry-after": "9", "x-request-id": "limited"}, stream=body),
            httpx2.Response(200, headers={"x-request-id": "ok"}, json={}),
        ]
    )
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []

    def on_retry(event: RetryEvent) -> None:
        retries.append(event)
        if expire:
            clock.monotonic.return_value += 2

    client = client_for(is_async, lambda _: next(responses)).with_options(
        on_retry=on_retry, on_call_finished=finished.append
    )
    try:
        with (
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch("anyio.sleep" if is_async else "openai._base_client.time.sleep") as sleep,
        ):
            clock.monotonic.return_value = 0
            with (
                rate_limit_retry_budget(10),
                pytest.raises(APITimeoutError) if expire else contextlib.nullcontext() as caught,
            ):
                if not stream:
                    await send(client)
                elif isinstance(client, AsyncOpenAI):
                    async with client.models.with_streaming_response.list():
                        pass
                else:
                    with client.models.with_streaming_response.list():
                        pass
    finally:
        await close(client)

    (retry,) = retries
    (summary,) = finished
    assert body.closed and (retry.reason, retry.status_code, retry.request_id) == ("timeout", 429, "limited")
    if expire:
        assert caught is not None and caught.value.__cause__ is error
        assert (summary.stop_reason, summary.status_code, summary.request_id) == (
            "retry_delay_exceeded",
            429,
            "limited",
        )
        assert summary.attempts_sent == 1
        sleep.assert_not_called()
    else:
        assert (summary.attempts_sent, summary.request_id) == (2, "ok")
        sleep.assert_called_once_with(9)


@pytest.mark.parametrize("headers", [{"retry-after": "1"}, {}])
@pytest.mark.parametrize("in_policy", [False, True])
async def test_rate_limit_after_cancellation_does_not_schedule_retry(headers: dict[str, str], in_policy: bool) -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []

    def handle(_: httpx2.Request) -> httpx2.Response:
        if not in_policy:
            scope.cancel()
        return httpx2.Response(429, headers={"x-request-id": "limited", **headers})

    def policy(*_: object) -> float:
        scope.cancel()
        return 1

    client = client_for(True, handle)
    assert isinstance(client, AsyncOpenAI)
    async with client:
        child = client.with_options(on_retry=retries.append, on_call_finished=finished.append)
        with anyio.CancelScope() as scope, contextlib.ExitStack() as stack:
            if in_policy:
                stack.enter_context(rate_limit_retry_budget(10))
                stack.enter_context(patch.object(child, "_calculate_retry_timeout", side_effect=policy))
            await send(child)
    assert scope.cancelled_caught and not retries
    (summary,) = finished
    assert (summary.outcome, summary.attempts_sent, summary.retries_sent, summary.total_wait) == ("cancelled", 1, 0, 0)
    assert (summary.status_code, summary.request_id) == (429, "limited")


@pytest.mark.parametrize("observed", [False, True])
@pytest.mark.parametrize(
    "case",
    [
        "refused",
        "interrupted",
        "interrupted_late",
        "recover",
        "date",
        "date_late",
        "past_late",
        "numeric_late",
        "cancel",
    ],
)
async def test_rate_limit_deadline_set_during_the_first_send(case: str, observed: bool) -> None:
    sends = 0
    finished: list[CallFinishedEvent] = []
    started = anyio.current_time()
    elapsed = 0
    failure = httpx2.RemoteProtocolError("interrupted")

    class Body(httpx2.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            nonlocal elapsed
            elapsed = 9
            if case.endswith("_late"):
                scope.deadline = started + 9.1
            if case.startswith("interrupted"):
                raise failure
            yield b'{"error":{"code":"rate_limit_exceeded"}}'

    def handle(_: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 2:
            return httpx2.Response(200, headers={"x-request-id": "ok"}, json={"data": []})
        if not case.endswith("_late"):
            scope.deadline = started + (10 if case == "recover" else 9.1)
        if case == "cancel":
            scope.cancel()
        headers = {"x-request-id": "limited"}
        if case in {"date", "date_late"}:
            headers["retry-after"] = email.utils.formatdate(10, usegmt=True)
        elif case == "past_late":
            headers["retry-after"] = email.utils.formatdate(0, usegmt=True)
        elif case == "numeric_late":
            headers["retry-after"] = "9"
        return httpx2.Response(429, headers=headers, stream=Body())

    client = client_for(True, handle)
    assert isinstance(client, AsyncOpenAI)
    async with client.with_options(on_call_finished=finished.append if observed else None) as client:
        with (
            anyio.CancelScope() as scope,
            patch("anyio.sleep") as sleep,
            patch("anyio.current_time", side_effect=lambda: started + elapsed),
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
        ):
            clock.time.side_effect = lambda: 1 + elapsed
            if case in {"refused", "past_late", "numeric_late"}:
                with pytest.raises(RateLimitError) as error:
                    await client.models.list()
                assert (error.value.status_code, error.value.code, error.value.request_id) == (
                    429,
                    "rate_limit_exceeded",
                    "limited",
                )
            elif case.startswith("interrupted"):
                with pytest.raises(APIConnectionError) as interrupted:
                    await client.models.list()
                assert interrupted.value.__cause__ is failure
            else:
                assert (await client.models.list()).data == []
    assert scope.cancelled_caught == (case == "cancel")
    assert sends == (2 if case in {"recover", "date", "date_late"} else 1)
    assert sleep.call_count == sends - 1
    if case == "recover":
        assert 0.375 <= sleep.call_args.args[0] <= 0.5
    if case in {"date", "date_late"}:
        sleep.assert_awaited_once_with(0)
    if observed:
        (summary,) = finished
        assert summary.attempts_sent == sends
        assert (summary.status_code, summary.request_id) == ((200, "ok") if sends == 2 else (429, "limited"))


@pytest.mark.parametrize("budgeted", [False, True])
@pytest.mark.parametrize("case", ["seconds", "backoff", "broken", "stream", "cancel", "date", "recover"])
async def test_rate_limit_deadline_set_by_retry_callback(case: str, budgeted: bool) -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    failure = httpx2.ReadError("interrupted")
    sends = 0

    def handle(_: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 2:
            return httpx2.Response(200, headers={"x-request-id": "ok"}, json={"data": []})
        headers = {"x-request-id": "limited"}
        if case not in {"broken", "backoff"}:
            headers["retry-after"] = email.utils.formatdate(4, usegmt=True) if case == "date" else "4"
        body = _InterruptedBody(failure) if case == "broken" else httpx2.ByteStream(b'{"error":{"code":"limited"}}')
        return httpx2.Response(429, headers=headers, stream=body)

    async def on_retry(event: RetryEvent) -> None:
        retries.append(event)
        clock.time.return_value = 4
        scope.deadline = anyio.current_time() + (5 if case == "recover" else 0.1)
        if case == "cancel":
            scope.cancel()

    client = client_for(True, handle)
    assert isinstance(client, AsyncOpenAI)
    async with client.with_options(on_retry=on_retry, on_call_finished=finished.append) as client:
        with (
            anyio.CancelScope() as scope,
            rate_limit_retry_budget(10) if budgeted else contextlib.nullcontext(),
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch("openai._base_client.random", return_value=0.8) as jitter,
            patch("anyio.sleep") as sleep,
        ):
            clock.time.return_value = 0
            if case == "broken":
                with pytest.raises(APIConnectionError) as interrupted:
                    await client.models.list()
                assert interrupted.value.__cause__ is failure
            elif case in {"seconds", "backoff", "stream"}:
                with pytest.raises(RateLimitError) as limited:
                    if case == "stream":
                        async with client.models.with_streaming_response.list():
                            pytest.fail("unexpected success")
                    else:
                        await client.models.list()
                assert (limited.value.status_code, limited.value.request_id) == (429, "limited")
                assert limited.value.code == (None if case == "stream" and not budgeted else "limited")
            else:
                assert (await client.models.list()).data == []
    (retry,) = retries
    (summary,) = finished
    assert retry.request_id == "limited" and summary.call_id == retry.call_id
    assert jitter.call_count == int(case in {"backoff", "broken"})
    assert scope.cancelled_caught == (case == "cancel")
    if case in {"date", "recover"}:
        sleep.assert_awaited_once_with(0 if case == "date" else 4)
        assert sends == summary.attempts_sent == 2 and summary.request_id == "ok"
    else:
        sleep.assert_not_called()
        assert sends == summary.attempts_sent == 1 and summary.request_id == "limited"
        assert summary.stop_reason == ("cancelled" if case == "cancel" else "retry_delay_exceeded")


@pytest.mark.parametrize("observed", [False, True])
@pytest.mark.parametrize("case", ["seconds", "backoff", "date", "recover", "cancel"])
async def test_rate_limit_deadline_set_while_closing_the_stream(case: str, observed: bool) -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    sends = 0

    class Body(httpx2.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            pytest.fail("the SDK should release the stream without reading it")
            yield b""

        async def aclose(self) -> None:
            clock.time.return_value = 4
            scope.deadline = anyio.current_time() + (5 if case == "recover" else 0.1)
            if case == "cancel":
                scope.cancel()

    def handle(_: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 2:
            return httpx2.Response(200, headers={"x-request-id": "ok"}, json={"data": []})
        headers = {"x-request-id": "limited"}
        if case != "backoff":
            headers["retry-after"] = email.utils.formatdate(4, usegmt=True) if case == "date" else "4"
        return httpx2.Response(429, headers=headers, stream=Body())

    client = client_for(True, handle)
    assert isinstance(client, AsyncOpenAI)
    async with client.with_options(
        on_retry=retries.append if observed else None, on_call_finished=finished.append if observed else None
    ) as client:
        with (
            anyio.CancelScope() as scope,
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch("anyio.sleep") as sleep,
        ):
            clock.time.return_value = 0
            if case in {"seconds", "backoff"}:
                with pytest.raises(RateLimitError) as limited:
                    async with client.models.with_streaming_response.list():
                        pytest.fail("unexpected success")
                assert (limited.value.status_code, limited.value.request_id, limited.value.code) == (
                    429,
                    "limited",
                    None,
                )
            else:
                async with client.models.with_streaming_response.list() as result:
                    assert (await result.parse()).data == []
    assert scope.cancelled_caught == (case == "cancel")
    if case in {"date", "recover"}:
        assert sends == 2
        sleep.assert_awaited_once_with(0 if case == "date" else 4)
    else:
        assert sends == 1
        sleep.assert_not_called()
    if observed:
        (summary,) = finished
        assert summary.attempts_sent == sends and len(retries) == sends - 1
        assert summary.request_id == ("ok" if sends == 2 else "limited")


@pytest.mark.parametrize("observed", [False, True])
@pytest.mark.parametrize(
    "x509, initial, budgeted",
    [(False, False, True), (True, False, True), (True, True, True), (False, False, False), (True, False, False)],
)
async def test_rate_limit_cancellation_while_preparing_the_next_attempt(
    x509: bool, initial: bool, budgeted: bool, observed: bool
) -> None:
    finished: list[CallFinishedEvent] = []
    sends = exchanges = 0

    async def key() -> str:
        if sends:
            scope.cancel()
        return "synthetic-key"

    def handle(request: httpx2.Request) -> httpx2.Response:
        nonlocal sends, exchanges
        if request.url.path == "/oauth/token":
            exchanges += 1
            if initial and exchanges == 1:
                return httpx2.Response(429, headers={"retry-after-ms": "1", "x-request-id": "issuer"})
            if sends or initial:
                scope.cancel()
            return httpx2.Response(200, json={"access_token": "synthetic-token", "expires_in": 0.0001})
        sends += 1
        return httpx2.Response(429, headers={"retry-after-ms": "1", "x-request-id": "limited"})

    client = AsyncOpenAI(
        api_key=None if x509 else key,
        workload_identity=x509_workload_identity(identity_provider_id="idp_example", service_account_id="svc_example")
        if x509
        else None,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle), trust_env=False),
        on_call_finished=finished.append if observed else None,
    )
    async with client:
        with anyio.CancelScope() as scope, rate_limit_retry_budget(10) if budgeted else contextlib.nullcontext():
            await client.models.list()
    assert scope.cancelled_caught and sends == (0 if initial else 1)
    if observed:
        (summary,) = finished
        assert (summary.outcome, summary.stop_reason, summary.attempts_sent) == ("cancelled", "cancelled", sends)
        assert (summary.status_code, summary.request_id) == ((None, None) if initial else (429, "limited"))


@pytest.mark.parametrize("when", ["cancel_on_wake", "before_headers", "during_read"])
async def test_silent_429_still_checks_the_caller_before_renewal(when: str) -> None:
    sends = exchanges = 0
    sleep = anyio.sleep
    cancel_on_wake = when == "cancel_on_wake"

    class Body(httpx2.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            scope.deadline = anyio.current_time() + 1
            yield b"partial"
            raise httpx2.ReadError("interrupted")

    async def wake(delay: float) -> None:
        assert delay == 0.001
        await sleep(delay)
        if cancel_on_wake:
            scope.cancel()

    def handle(request: httpx2.Request) -> httpx2.Response:
        nonlocal sends, exchanges
        if request.url.path == "/oauth/token":
            exchanges += 1
            if exchanges == 1:
                return httpx2.Response(200, json={"access_token": "synthetic-token", "expires_in": 0.0001})
            if when == "during_read":
                return httpx2.Response(429, headers={"retry-after": "4"}, stream=Body())
            scope.deadline = anyio.current_time() + 1
            return httpx2.Response(429, headers={"retry-after": "4"})
        sends += 1
        return httpx2.Response(
            429, headers={"retry-after-ms": "1", "x-request-id": "first"}, json={"error": {"code": "limited"}}
        )

    async with AsyncOpenAI(
        workload_identity=x509_workload_identity(identity_provider_id="idp_example", service_account_id="svc_example"),
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle), trust_env=False),
    ) as client:
        with anyio.CancelScope() as scope, patch("anyio.sleep", side_effect=wake):
            if cancel_on_wake:
                await client.models.list()
            else:
                with pytest.raises(RateLimitError) as limited:
                    await client.models.list()
                assert (limited.value.code, limited.value.request_id) == ("limited", "first")
    assert scope.cancelled_caught == cancel_on_wake
    assert sends == 1 and exchanges == (1 if cancel_on_wake else 2)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("initial", [False, True])
@pytest.mark.parametrize(
    "budget, native, late, issuer, status",
    [
        (10, None, False, "complete", 429),
        (100, None, True, "complete", 429),
        (100, None, False, "complete", 429),
        (None, None, False, "complete", 429),
        (100, 10, False, "complete", 429),
        (None, 10, False, "complete", 429),
        (10, None, False, "interrupted", 429),
        (100, None, False, "interrupted", 429),
        (None, None, False, "interrupted", 429),
        (None, 10, False, "interrupted", 429),
        (None, None, False, "stop", 429),
        (10, None, False, "interrupted", 503),
        (100, None, False, "interrupted", 503),
        (None, None, False, "interrupted", 503),
        (10, None, False, "stop", 503),
    ],
)
async def test_rate_limit_budget_during_x509_token_exchange(
    is_async: bool, initial: bool, budget: int | None, native: int | None, late: bool, issuer: str, status: int
) -> None:
    now = 0.0
    sends: list[float] = []
    exchanges: list[float] = []
    waits: list[float] = []
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    body = {"error": {"code": "rate_limit_exceeded", "message": "try later"}}
    stream = _InterruptedBody(httpx2.ReadError("issuer detail"))
    interrupted = issuer == "interrupted" or issuer == "stop" and (status == 429 or not initial)

    def advance(delay: float) -> None:
        nonlocal now
        waits.append(delay)
        now += delay + (10 if late and delay == 90 else 0)

    def handle(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/oauth/token":
            exchanges.append(now)
            if len(exchanges) == (1 if initial else 2):
                headers = {"retry-after": "90", "x-request-id": "issuer"}
                if issuer == "stop":
                    headers["x-should-retry"] = "false"
                if interrupted:
                    return httpx2.Response(status, headers=headers, stream=stream)
                return httpx2.Response(status, headers=headers, json={"error": "issuer detail"})
            return httpx2.Response(200, json={"access_token": "synthetic-token", "expires_in": 0.5})
        sends.append(now)
        if not initial and len(sends) == 1:
            return httpx2.Response(429, headers={"retry-after": "1", "x-request-id": "first"}, json=body)
        return httpx2.Response(200, headers={"x-request-id": "last"}, json={"ok": True})

    identity = x509_workload_identity(identity_provider_id="idp_example", service_account_id="svc_example")
    transport = httpx2.MockTransport(handle)
    client = (
        AsyncOpenAI(workload_identity=identity, http_client=httpx2.AsyncClient(transport=transport, trust_env=False))
        if is_async
        else OpenAI(workload_identity=identity, http_client=httpx2.Client(transport=transport, trust_env=False))
    )
    bounded = budget is not None or (is_async and native is not None)
    # An interrupted initial 503 still follows ordinary transport backoff.
    wait = 0.5 if interrupted and (not bounded or status == 503 and initial) else 90.0
    fits = issuer != "stop" and (budget is None or budget > wait) and (not is_async or native is None or native > wait)
    recover = fits and not late
    try:
        with (
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch("openai.auth._workload.time", clock),
            patch("openai.auth._x509.time", clock),
            patch("anyio.sleep", side_effect=advance),
        ):
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = advance
            with (
                rate_limit_retry_budget(budget) if budget is not None else contextlib.nullcontext(),
                anyio.fail_after(native) if native is not None else contextlib.nullcontext(),
            ):
                observed = client.with_options(on_retry=retries.append, on_call_finished=finished.append)
                if recover:
                    assert await send(observed) == {"ok": True}
                elif initial or issuer == "stop":
                    with pytest.raises(OpenAIError, match=f"^Token exchange failed with status {status}$"):
                        await send(observed)
                else:
                    with pytest.raises(RateLimitError) as exc:
                        await send(observed)
                    assert (exc.value.status_code, exc.value.code, exc.value.request_id) == (
                        429,
                        "rate_limit_exceeded",
                        "first",
                    )
                    assert exc.value.response.json() == body
    finally:
        await close(client)
    if interrupted:
        assert stream.closed
    (summary,) = finished
    if initial:
        assert waits == ([wait] if fits else [])
        assert exchanges == ([0, wait] if recover else [0])
        assert sends == ([wait] if recover else [])
        assert not retries
        assert (summary.attempts_sent, summary.retries_sent, summary.total_wait) == (len(sends), 0, 0)
        assert (summary.status_code, summary.request_id) == ((200, "last") if recover else (None, None))
        return
    assert waits == ([1, wait] if fits else [1])
    assert exchanges == ([0, 1, 1 + wait] if recover else [0, 1])
    assert sends == ([0, 1 + wait] if recover else [0])
    (event,) = retries
    assert (event.call_id, event.request_id, event.planned_delay) == (summary.call_id, "first", 1)
    assert (summary.attempts_sent, summary.retries_sent, summary.total_wait) == (len(sends), len(sends) - 1, 1)
    if issuer == "stop":
        assert summary.request_id is None and summary.status_code is None
        return
    assert (summary.status_code, summary.request_id, summary.stop_reason) == (
        (200, "last", "success") if recover else (429, "first", "retry_delay_exceeded")
    )


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("budget", [10, 100])
async def test_issuer_429_after_unauthorized_replay_uses_the_shared_budget(is_async: bool, budget: int) -> None:
    paths: list[str] = []
    finished: list[CallFinishedEvent] = []
    replies = iter(
        [
            httpx2.Response(200, json={"access_token": "old-token", "expires_in": 3600}),
            httpx2.Response(401, headers={"x-request-id": "unauthorized"}),
            httpx2.Response(429, headers={"retry-after": "90"}, stream=_InterruptedBody(httpx2.ReadError("private"))),
            httpx2.Response(200, json={"access_token": "new-token", "expires_in": 3600}),
            httpx2.Response(200, headers={"x-request-id": "last"}, json={"data": []}),
        ]
    )

    def handle(request: httpx2.Request) -> httpx2.Response:
        paths.append(request.url.path)
        return next(replies)

    identity = x509_workload_identity(identity_provider_id="idp_example", service_account_id="svc_example")
    transport = httpx2.MockTransport(handle)
    client = (
        AsyncOpenAI(workload_identity=identity, http_client=httpx2.AsyncClient(transport=transport, trust_env=False))
        if is_async
        else OpenAI(workload_identity=identity, http_client=httpx2.Client(transport=transport, trust_env=False))
    )
    try:
        observed = client.with_options(on_call_finished=finished.append)
        with (
            rate_limit_retry_budget(budget),
            patch("anyio.sleep" if is_async else "openai.auth._x509.time.sleep") as sleep,
        ):
            if budget == 10:
                with pytest.raises(OpenAIError, match="^Token exchange failed with status 429$"):
                    await send(observed)
                sleep.assert_not_called()
            else:
                assert await send(observed) == {"data": []}
                sleep.assert_called_once_with(90)
    finally:
        await close(client)
    (event,) = finished
    expected = ["/oauth/token", "/v1/private-path", "/oauth/token"]
    assert paths == (expected if budget == 10 else [*expected, "/oauth/token", "/v1/private-path"])
    assert (event.attempts_sent, event.status_code, event.request_id) == (
        (1, None, None) if budget == 10 else (2, 200, "last")
    )


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    "first, second, budget, late, waits, recover",
    [
        (429, "503", 10, False, [1], False),
        (429, "503", 100, False, [1, 90], True),
        (429, "503", 100, True, [1, 90], False),
        (429, "timeout", 1.5, False, [1], False),
        (429, "timeout", 10, False, [1, 1], True),
        (503, "503", 10, False, [1, 90], True),
        (429, "interrupted 503", 10, False, [1], False),
        (429, "interrupted 503", 100, False, [1, 90], True),
        (429, "interrupted 422", 10, False, [1], False),
        (429, "interrupted 422", 100, False, [1, 90], True),
    ],
)
async def test_initial_issuer_budget_survives_a_different_error(
    is_async: bool, first: int, second: str, budget: float, late: bool, waits: list[int], recover: bool
) -> None:
    now = 0.0
    exchanges: list[float] = []
    sends: list[float] = []
    delays: list[float] = []
    finished: list[CallFinishedEvent] = []
    failure = httpx2.ReadTimeout("issuer detail")
    status = 422 if second == "interrupted 422" else 503

    def advance(delay: float) -> None:
        nonlocal now
        delays.append(delay)
        now += delay + (10 if late and len(delays) == 2 else 0)

    def handle(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/oauth/token":
            exchanges.append(now)
            if len(exchanges) == 1:
                return httpx2.Response(first, headers={"retry-after": "1"})
            if len(exchanges) == 2:
                if second == "timeout":
                    raise failure
                headers = {"retry-after": "90", "x-request-id": "issuer"}
                if status == 422:
                    headers["x-should-retry"] = "true"
                if second.startswith("interrupted"):
                    return httpx2.Response(status, headers=headers, stream=_InterruptedBody(failure))
                return httpx2.Response(status, headers=headers)
            return httpx2.Response(200, json={"access_token": "synthetic-token", "expires_in": 3600})
        sends.append(now)
        return httpx2.Response(200, headers={"x-request-id": "last"}, json={"ok": True})

    identity = x509_workload_identity(identity_provider_id="idp_example", service_account_id="svc_example")
    transport = httpx2.MockTransport(handle)
    client = (
        AsyncOpenAI(workload_identity=identity, http_client=httpx2.AsyncClient(transport=transport, trust_env=False))
        if is_async
        else OpenAI(workload_identity=identity, http_client=httpx2.Client(transport=transport, trust_env=False))
    )
    try:
        with (
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai.auth._x509.time", clock),
            patch("anyio.sleep", side_effect=advance),
        ):
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = advance
            observed = client.with_options(on_call_finished=finished.append)
            with rate_limit_retry_budget(budget):
                if recover:
                    assert await send(observed) == {"ok": True}
                elif second == "timeout":
                    with pytest.raises(APITimeoutError) as exc:
                        await send(observed)
                    assert exc.value.__cause__ is failure
                else:
                    with pytest.raises(OpenAIError, match=f"^Token exchange failed with status {status}$"):
                        await send(observed)
    finally:
        await close(client)
    assert delays == waits
    assert exchanges == ([0, 1, sum(waits)] if recover else [0, 1])
    assert sends == ([sum(waits)] if recover else [])
    (summary,) = finished
    assert (summary.attempts_sent, summary.retries_sent, summary.total_wait) == (len(sends), 0, 0)
    assert (summary.status_code, summary.request_id) == ((200, "last") if recover else (None, None))


@pytest.mark.parametrize("interrupted", [False, True])
async def test_issuer_429_honors_a_deadline_first_set_during_a_later_read(interrupted: bool) -> None:
    waits: list[float] = []
    exchanges: list[str] = []

    class LaterBody(_InterruptedBody):
        @override
        async def __aiter__(self) -> AsyncIterator[bytes]:
            scope.deadline = anyio.current_time() + 10
            async for chunk in super().__aiter__():
                yield chunk

    def handle(request: httpx2.Request) -> httpx2.Response:
        exchanges.append(request.url.path)
        if len(exchanges) == 1:
            body = _InterruptedBody(httpx2.ReadError("private")) if interrupted else None
            return httpx2.Response(429, headers={"retry-after": "1"}, stream=body)
        return httpx2.Response(503, headers={"retry-after": "90"}, stream=LaterBody(httpx2.ReadError("private")))

    async with AsyncOpenAI(
        workload_identity=x509_workload_identity(identity_provider_id="idp_example", service_account_id="svc_example"),
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle), trust_env=False),
    ) as client:
        with anyio.CancelScope() as scope, patch("anyio.sleep", side_effect=waits.append):
            with pytest.raises(OpenAIError, match="^Token exchange failed with status 503$"):
                await send(client)
    assert exchanges == ["/oauth/token", "/oauth/token"]
    assert waits == [0.5 if interrupted else 1]


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize(
    "budget, status, headers, code, delay, source",
    [
        (11, 429, {"retry-after": "90"}, "rate_limit_exceeded", None, "retry_delay_exceeded"),
        (91, 429, {"retry-after": "90"}, "rate_limit_exceeded", None, "retry_delay_exceeded"),
        (100, 429, {"retry-after": "90"}, "rate_limit_exceeded", 90, "retry-after"),
        (310, 429, {"retry-after": "300"}, "flex_unavailable", 300, "retry-after"),
        (
            310,
            429,
            {"retry-after-ms": "-1", "retry-after": "Thu, 01 Jan 2026 00:05:00 GMT"},
            "unknown",
            300,
            "retry-after",
        ),
        (310, 503, {"retry-after": "300"}, "overloaded", None, "retry_delay_exceeded"),
        (310, 429, {"retry-after": "1e999"}, "unknown", None, "retry_delay_exceeded"),
        (310, 429, {"retry-after-ms": "150_000", "retry-after": "300"}, "unknown", None, "retry_delay_exceeded"),
        (310, 429, {"x-should-retry": "false", "retry-after": "300"}, "rate_limit_exceeded", None, "non_retryable"),
        (11, 429, {"retry-after-ms": "250", "retry-after": "90"}, "insufficient_quota", 0.25, "retry-after-ms"),
        (11, 429, {"retry-after-ms": "NaN", "retry-after": "90"}, "unknown", None, "retry_delay_exceeded"),
        (11, 429, {}, "insufficient_quota", 0.5, "backoff"),
        (11, 429, {"retry-after": "invalid", "x-ratelimit-reset-requests": "90s"}, "unknown", 0.5, "backoff"),
        (11, 404, {"x-should-retry": "true", "retry-after": "90"}, "unknown", 90, "retry-after"),
        (1.01, 429, {}, "insufficient_quota", None, "retry_delay_exceeded"),
        (1.01, 429, {"retry-after": "invalid"}, "unknown", None, "retry_delay_exceeded"),
    ],
)
async def test_rate_limit_retry_budget(
    is_async: bool, budget: float, status: int, headers: dict[str, str], code: str, delay: float | None, source: str
) -> None:
    now = 0.0
    sends: list[float] = []
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    body = {"error": {"code": code, "message": "try later"}}

    def advance(seconds: float) -> None:
        nonlocal now
        now += seconds

    def handle(_: httpx2.Request) -> httpx2.Response:
        sends.append(now)
        if len(sends) == 1:
            advance(1)
            return httpx2.Response(status, headers={**headers, "x-request-id": "first"}, json=body)
        return httpx2.Response(200, headers={"x-request-id": "last"}, json={"ok": True})

    client = client_for(is_async, handle)
    try:
        with (
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch("openai._base_client.random", return_value=0.8 if budget == 1.01 else 0) as jitter,
            patch("anyio.sleep", side_effect=advance),
        ):
            clock.monotonic.side_effect = lambda: now
            clock.time.return_value = 1767225600
            clock.sleep.side_effect = advance
            with rate_limit_retry_budget(budget):
                observed = client.with_options(timeout=2, on_retry=retries.append, on_call_finished=finished.append)
                if delay is None:
                    with pytest.raises(RateLimitError if status == 429 else APIStatusError) as exc:
                        await send(observed)
                    assert (exc.value.status_code, exc.value.code, exc.value.request_id) == (status, code, "first")
                    assert exc.value.response.json() == body and exc.value.body == body["error"]
                else:
                    assert await send(observed) == {"ok": True}
    finally:
        await close(client)

    (summary,) = finished
    if source == "backoff" or budget == 1.01:
        jitter.assert_called_once_with()
    assert summary.call_id and summary.elapsed == now
    if delay is None:
        assert sends == [0] and retries == []
        assert (summary.status_code, summary.request_id, summary.outcome, summary.stop_reason) == (
            status,
            "first",
            "error",
            source,
        )
        assert (summary.attempts_sent, summary.retries_sent, summary.total_wait, now) == (1, 0, 0, 1)
    else:
        assert sends == [0, 1 + delay]
        (event,) = retries
        assert (event.call_id, event.status_code, event.request_id) == (summary.call_id, status, "first")
        assert (event.attempt, event.next_attempt, event.max_attempts, event.reason) == (1, 2, 3, "http")
        assert (event.planned_delay, event.delay_source) == (delay, source)
        assert event.server_delay == (None if source == "backoff" else delay)
        assert (summary.status_code, summary.request_id, summary.outcome) == (200, "last", "success")
        assert (summary.attempts_sent, summary.retries_sent, summary.total_wait) == (2, 1, delay)


@pytest.mark.parametrize("is_async", [False, True])
async def test_rate_limit_budget_nests_and_resets_without_observers(is_async: bool) -> None:
    client = client_for(is_async, lambda _: httpx2.Response(429, headers={"retry-after": "300"}))
    try:
        with patch("anyio.sleep" if is_async else "time.sleep") as wait:
            with rate_limit_retry_budget(310):
                with rate_limit_retry_budget(10), rate_limit_retry_budget(310), pytest.raises(RateLimitError):
                    await send(client)
                wait.assert_not_called()
                with pytest.raises(RateLimitError):
                    await send(client.with_options(max_retries=1))
                wait.assert_called_once_with(300)
            with pytest.raises(RateLimitError):
                await send(client)
            wait.assert_called_once_with(300)
    finally:
        await close(client)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("overrun", ["callback", "sleep", "prepare"])
async def test_rate_limit_budget_expiring_after_notification(is_async: bool, overrun: str) -> None:
    now = 0.0
    sends = 0
    finished: list[CallFinishedEvent] = []
    body = b'{"error":{"code":"rate_limit_exceeded","message":"try later"}}'
    response = httpx2.Response(
        429, headers={"retry-after": "90", "x-request-id": "limited"}, stream=httpx2.ByteStream(body)
    )

    def handle(_: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return response if sends == 1 else httpx2.Response(200)

    def on_retry(_: RetryEvent) -> None:
        nonlocal now
        if overrun == "callback":
            now += 20

    def sleep(seconds: float) -> None:
        nonlocal now
        assert response.is_closed
        now += seconds + (20 if overrun == "sleep" else 0)

    def prepare(_: httpx2.Request) -> None:
        nonlocal now
        if overrun == "prepare" and sends:
            now += 20

    client = client_for(is_async, handle).with_options(on_retry=on_retry, on_call_finished=finished.append)
    try:
        with (
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch.object(client, "_prepare_request", side_effect=prepare),
            patch("anyio.sleep", side_effect=sleep),
        ):
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = sleep
            with rate_limit_retry_budget(100), pytest.raises(RateLimitError) as exc:
                if isinstance(client, AsyncOpenAI):
                    await client.responses.create(model="synthetic", input="test", stream=True)
                else:
                    client.responses.create(model="synthetic", input="test", stream=True)
    finally:
        await close(client)
    assert sends == 1 and response.is_closed and exc.value.response.content == body
    assert (exc.value.code, exc.value.request_id) == ("rate_limit_exceeded", "limited")
    (summary,) = finished
    assert (summary.stop_reason, summary.status_code, summary.request_id) == ("retry_delay_exceeded", 429, "limited")
    assert (summary.attempts_sent, summary.retries_sent) == (1, 0)
    assert summary.total_wait == {"callback": 0, "sleep": 110, "prepare": 90}[overrun]


@pytest.mark.parametrize("seconds", [-1, float("nan"), float("inf"), 1e99])
def test_invalid_rate_limit_retry_budget(seconds: float) -> None:
    with pytest.raises(ValueError), rate_limit_retry_budget(seconds):
        pytest.fail("an invalid budget should be rejected")


@pytest.mark.parametrize("size", [-1, 0.5, True])
def test_invalid_saved_error_allowance(size: int) -> None:
    with (
        pytest.raises(ValueError, match="max_saved_error_bytes"),
        rate_limit_retry_budget(10, max_saved_error_bytes=size),
    ):
        pytest.fail("an invalid byte allowance should be rejected")


@pytest.mark.parametrize("is_async", [False, True])
async def test_network_errors_reset_response_and_keep_backoff(is_async: bool) -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    calls = 0

    def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx2.Response(429, headers={"x-request-id": "first", "retry-after-ms": "0"})
        if calls == 2:
            raise httpx2.ReadTimeout("synthetic timeout", request=request)
        raise httpx2.ConnectError("synthetic connection error", request=request)

    client = client_for(is_async, handler)
    try:
        observed = client.with_options(max_retries=3, on_retry=retries.append, on_call_finished=finished.append)
        with (
            patch("openai._base_client.random", return_value=0.0) as jitter,
            patch("openai._base_client.anyio.sleep" if is_async else "openai._base_client.time.sleep") as sleep,
            pytest.raises(APIConnectionError),
        ):
            await send(observed)
    finally:
        await close(client)
    assert jitter.call_count == 3
    assert [event.planned_delay for event in retries] == [call.args[0] for call in sleep.call_args_list] == [0.5, 1, 2]
    assert [event.reason for event in retries] == ["http", "timeout", "connection"]
    assert [event.server_delay for event in retries] == [0, None, None]
    assert all(event.delay_source == "backoff" for event in retries)
    (summary,) = finished
    assert all(event.status_code is None and event.request_id is None for event in [*retries[1:], summary])
    assert (summary.attempts_sent, summary.retries_sent, summary.stop_reason) == (4, 3, "retries_exhausted")


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("interrupted", [False, True])
async def test_cancelled_future_stops_retry(is_async: bool, interrupted: bool) -> None:
    body = _InterruptedBody(httpx2.RemoteProtocolError("incomplete body")) if interrupted else None
    future: concurrent.futures.Future[None] = concurrent.futures.Future()
    future.cancel()
    requests: list[httpx2.Request] = []
    finished: list[CallFinishedEvent] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx2.Response(429, headers={"retry-after-ms": "1"}, stream=body)
        return httpx2.Response(200, json={})

    client = client_for(is_async, handler)
    try:
        observed = client.with_options(on_retry=lambda _: future.result(), on_call_finished=finished.append)
        with pytest.raises(concurrent.futures.CancelledError):
            await send(observed)
    finally:
        await close(client)

    (summary,) = finished
    assert (summary.outcome, summary.stop_reason, summary.status_code) == ("cancelled", "cancelled", 429)
    assert len(requests) == summary.attempts_sent == 1
    assert body is None or body.closed
    assert summary.retries_sent == summary.total_wait == 0


@pytest.mark.parametrize("backend", ["asyncio", "trio"])
def test_cancelled_scope_delivers_completion(backend: str) -> None:
    async def run() -> None:
        finished: list[CallFinishedEvent] = []

        async def cancel_request(_: httpx2.Request) -> httpx2.Response:
            scope.cancel()
            await anyio.sleep(0)
            pytest.fail("the request should have been cancelled")

        async def record(event: CallFinishedEvent) -> None:
            await anyio.sleep(0)
            finished.append(event)

        async with AsyncOpenAI(
            api_key="synthetic-key",
            base_url=BASE_URL,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(cancel_request), trust_env=False),
            on_call_finished=record,
        ) as client:
            with anyio.CancelScope() as scope:
                await client.models.list()
                pytest.fail("cancellation must propagate to the caller")

        assert scope.cancelled_caught
        (summary,) = finished
        assert (summary.outcome, summary.stop_reason, summary.attempts_sent) == ("cancelled", "cancelled", 1)

    anyio.run(run, backend=backend)


@pytest.mark.parametrize("interrupted", [False, True])
async def test_cancel_during_wait(interrupted: bool) -> None:
    body = _InterruptedBody(httpx2.RemoteProtocolError("incomplete body")) if interrupted else None
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    waiting = asyncio.Event()

    def handler(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(429, headers={"x-request-id": "first", "retry-after": "60"}, stream=body)

    async def wait(delay: float) -> None:
        waiting.set()
        await asyncio.sleep(delay)

    async def on_finished(event: CallFinishedEvent) -> None:
        finished.append(event)

    async with AsyncOpenAI(
        api_key="synthetic-key",
        base_url=BASE_URL,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler), trust_env=False),
        on_retry=retries.append,
        on_call_finished=on_finished,
    ) as client:
        with patch("openai._base_client.anyio.sleep", wait):
            task = asyncio.create_task(send(client))
            await asyncio.wait_for(waiting.wait(), timeout=5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
    (retry,) = retries
    (summary,) = finished
    assert retry.next_attempt == 2 and retry.planned_delay == 60
    assert (summary.attempts_sent, summary.retries_sent, summary.request_id) == (1, 0, "first")
    assert (summary.outcome, summary.stop_reason) == ("cancelled", "cancelled")
    assert 0 < summary.total_wait < retry.planned_delay
    assert body is None or body.closed


@pytest.mark.parametrize("is_async", [False, True])
async def test_copies_inherit_override_and_disable_independently(is_async: bool) -> None:
    original: list[CallFinishedEvent] = []
    replacement: list[CallFinishedEvent] = []
    retries: list[RetryEvent] = []
    client = client_for(is_async, lambda _request: httpx2.Response(429, headers={"retry-after-ms": "1"}))
    try:
        parent = client.with_options(on_retry=retries.append, on_call_finished=original.append, max_retries=1)
        for child in (
            parent.copy(on_retry=None),
            parent.with_options(on_call_finished=replacement.append),
            parent.with_options(on_call_finished=None),
            parent,
        ):
            with pytest.raises(RateLimitError):
                await send(child)
    finally:
        await close(client)
    assert len(original) == 2 and len(replacement) == 1 and len(retries) == 3
    assert retries[0].call_id == replacement[0].call_id
    assert retries[2].call_id == original[1].call_id
    assert len({original[0].call_id, *(event.call_id for event in retries)}) == 4


@pytest.mark.parametrize("is_async", [False, True])
async def test_credential_failure_precedes_first_attempt(is_async: bool) -> None:
    finished: list[CallFinishedEvent] = []

    def unavailable() -> str:
        raise ValueError("synthetic token failure")

    def unexpected(_request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("unexpected API call")

    identity = WorkloadIdentity(
        identity_provider_id="idp_example",
        service_account_id="sa_example",
        provider={"token_type": "jwt", "get_token": unavailable},
    )
    transport = httpx2.MockTransport(unexpected)
    client = (
        AsyncOpenAI(
            workload_identity=identity,
            on_call_finished=finished.append,
            http_client=httpx2.AsyncClient(transport=transport, trust_env=False),
        )
        if is_async
        else OpenAI(
            workload_identity=identity,
            on_call_finished=finished.append,
            http_client=httpx2.Client(transport=transport, trust_env=False),
        )
    )
    try:
        with pytest.raises(ValueError, match="synthetic token failure"):
            if isinstance(client, AsyncOpenAI):
                await client.models.list()
            else:
                client.models.list()
    finally:
        await close(client)
    (event,) = finished
    assert (event.outcome, event.attempts_sent, event.retries_sent) == ("error", 0, 0)
    assert event.status_code is None and event.request_id is None


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("initial_503", [False, True])
async def test_token_timeout_positions(is_async: bool, initial_503: bool) -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(503, headers={"x-request-id": "first", "retry-after-ms": "1"})

    identity = WorkloadIdentity(
        identity_provider_id="idp_example",
        service_account_id="sa_example",
        provider={"token_type": "jwt", "get_token": lambda: "synthetic"},
    )
    transport = httpx2.MockTransport(handler)
    client = (
        AsyncOpenAI(workload_identity=identity, http_client=httpx2.AsyncClient(transport=transport, trust_env=False))
        if is_async
        else OpenAI(workload_identity=identity, http_client=httpx2.Client(transport=transport, trust_env=False))
    )
    tokens: list[str | Exception] = [httpx2.ReadTimeout("synthetic token timeout") for _ in range(3)]
    if initial_503:
        tokens[0] = "synthetic"
    try:
        observed = client.with_options(max_retries=2, on_retry=retries.append, on_call_finished=finished.append)
        with (
            patch.object(WorkloadIdentityAuth, "get_token", side_effect=tokens),
            patch("openai._base_client.anyio.sleep" if is_async else "openai._base_client.time.sleep"),
            pytest.raises(APITimeoutError),
        ):
            await send(observed)
    finally:
        await close(client)

    assert [(e.attempt, e.next_attempt, e.max_attempts) for e in retries] == [(1, 2, 3), (2, 3, 3)]
    if initial_503:
        assert (retries[0].reason, retries[0].status_code, retries[0].request_id) == ("http", 503, "first")
    timeouts = retries[1:] if initial_503 else retries
    assert all(e.reason == "timeout" and e.status_code is None and e.request_id is None for e in timeouts)
    (summary,) = finished
    assert summary.status_code is None and summary.request_id is None
    assert summary.attempts_sent == len(requests) == int(initial_503)
    assert (summary.retries_sent, summary.stop_reason) == (0, "retries_exhausted")


def test_one_shot_body_suppresses_retry() -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    transport = httpx2.MockTransport(lambda _request: httpx2.Response(429, headers={"x-should-retry": "true"}))
    with (
        OpenAI(
            api_key="synthetic-key",
            base_url=BASE_URL,
            http_client=httpx2.Client(transport=transport, trust_env=False),
            on_retry=retries.append,
            on_call_finished=finished.append,
        ) as client,
        pytest.raises(RateLimitError),
    ):
        client.post("/upload", content=iter([b"body"]), cast_to=httpx2.Response)

    assert not retries
    (event,) = finished
    assert (event.stop_reason, event.attempts_sent) == ("streaming_body", 1)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("rewind_fails", [False, True])
async def test_streamed_429_checks_multipart_rewind_before_timeout_policy(is_async: bool, rewind_fails: bool) -> None:
    upload = io.BytesIO(b"synthetic upload")
    data = b'{"error":{"code":"rate_limit_exceeded"}}'
    limited = httpx2.Response(
        429, headers={"retry-after": "1", "x-request-id": "first"}, stream=httpx2.ByteStream(data)
    )
    requests: list[bytes] = []
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request.content)
        if rewind_fails:
            upload.close()
        return limited if len(requests) == 1 else httpx2.Response(200, headers={"x-request-id": "ok"}, json={})

    client = client_for(is_async, handle).with_options(on_retry=retries.append, on_call_finished=finished.append)
    try:
        with (
            rate_limit_retry_budget(10, max_saved_error_bytes=0),
            patch.object(client, "_calculate_retry_timeout", wraps=client._calculate_retry_timeout) as policy,
            patch("anyio.sleep" if is_async else "openai._base_client.time.sleep") as sleep,
            pytest.raises(RateLimitError) if rewind_fails else contextlib.nullcontext() as caught,
        ):
            if isinstance(client, AsyncOpenAI):
                async with client.files.with_streaming_response.create(
                    file=("upload.txt", upload), purpose="assistants"
                ):
                    pass
            else:
                with client.files.with_streaming_response.create(file=("upload.txt", upload), purpose="assistants"):
                    pass
    finally:
        await close(client)
        upload.close()
    (summary,) = finished
    assert limited.is_closed and all(b"synthetic upload" in body for body in requests)
    assert summary.attempts_sent == len(requests) == (1 if rewind_fails else 2)
    if caught is not None:
        assert caught.value.response.content == data and caught.value.code == "rate_limit_exceeded"
        assert (caught.value.status_code, caught.value.request_id) == (429, "first")
        assert summary.stop_reason == "streaming_body" and not retries
        policy.assert_not_called()
        sleep.assert_not_called()
    else:
        assert not limited.is_stream_consumed and summary.request_id == "ok"
        assert len(retries) == policy.call_count == 1
        sleep.assert_called_once_with(1)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("with_callback", [False, True])
async def test_raw_response_call_summary(is_async: bool, with_callback: bool) -> None:
    finished: list[CallFinishedEvent] = []
    responses = iter(
        [
            httpx2.Response(429, headers={"retry-after-ms": "1", "x-request-id": "first"}),
            httpx2.Response(200, headers={"x-request-id": "last"}, json={"object": "list", "data": []}),
        ]
    )
    client = client_for(is_async, lambda _: next(responses))
    try:
        if with_callback:
            client = client.with_options(on_call_finished=finished.append)
        if isinstance(client, AsyncOpenAI):
            response = await client.models.with_raw_response.list()
        else:
            response = client.models.with_raw_response.list()

        summary = response.call_summary
        assert isinstance(summary, CallFinishedEvent)
        assert (summary.outcome, summary.status_code, summary.request_id) == ("success", 200, "last")
        assert summary.attempts_sent == 2
        assert summary.retries_sent == response.retries_taken == 1
        assert 0 < summary.total_wait <= summary.elapsed
        assert response.parse().data == []
        assert response.call_summary is summary
        if with_callback:
            (event,) = finished
            assert summary is event
        else:
            assert finished == []
    finally:
        await close(client)


async def test_async_streaming_response_call_summary_without_callbacks() -> None:
    raw = httpx2.Response(200, stream=httpx2.ByteStream(b'{"data":[],"object":"list"}'))
    async with AsyncOpenAI(
        api_key="synthetic-key",
        base_url=BASE_URL,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(lambda _: raw), trust_env=False),
    ) as client:
        async with client.models.with_streaming_response.list() as response:
            summary = response.call_summary
            assert summary is not None
            assert (summary.attempts_sent, summary.retries_sent, summary.total_wait) == (1, 0, 0)
            assert not raw.is_stream_consumed
            assert (await response.parse()).data == []
            assert response.call_summary is summary


def test_finish_on_stream_handoff() -> None:
    finished: list[CallFinishedEvent] = []
    transport = httpx2.MockTransport(lambda _request: httpx2.Response(200, json={"data": [], "object": "list"}))
    with (
        OpenAI(
            api_key="synthetic-key",
            base_url=BASE_URL,
            http_client=httpx2.Client(transport=transport, trust_env=False),
            on_call_finished=finished.append,
        ) as client,
        client.models.with_streaming_response.list() as response,
    ):
        (event,) = finished
        assert event.outcome == "success"
        assert response.call_summary is event
        assert response.parse().data == []
    assert len(finished) == 1


AUDIO_INPUT = b"\x00private audio\xff"


def truncated_audio_reply(endpoint: str) -> httpx2.Response:
    class Body(httpx2.SyncByteStream, httpx2.AsyncByteStream):
        def __iter__(self) -> collections.abc.Iterator[bytes]:
            yield b"private prefix" if endpoint == "speech" else b'{"text":"private'
            raise httpx2.RemoteProtocolError("incomplete body")

        async def __aiter__(self) -> collections.abc.AsyncIterator[bytes]:
            for chunk in self:
                yield chunk

    content_type = "audio/wav" if endpoint == "speech" else "application/json"
    return httpx2.Response(
        200, headers={"x-request-id": "req_audio", "content-length": "100", "content-type": content_type}, stream=Body()
    )


async def send_audio(client: OpenAI | AsyncOpenAI, method: str, chunks: list[bytes]) -> None:
    if method == "streamed_speech":
        stream = client.audio.speech.with_streaming_response.create(
            model="synthetic", voice="alloy", input="private text", response_format="wav"
        )
        if isinstance(stream, contextlib.AbstractAsyncContextManager):
            async with stream as response:
                async for chunk in response.iter_bytes():
                    chunks.append(chunk)
        else:
            with stream as response:
                chunks.extend(response.iter_bytes())
        return

    if method == "speech":
        result = client.audio.speech.create(
            model="synthetic", voice="alloy", input="private text", response_format="wav"
        )
    else:
        result = client.audio.transcriptions.create(
            model="synthetic",
            file=("private.wav", AUDIO_INPUT, "audio/wav"),
            response_format="verbose_json",
            timestamp_granularities=["word", "segment"],
            stream=False,
        )
    if inspect.isawaitable(result):
        await result


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("disable_retries", [False, True])
@pytest.mark.parametrize(
    "method, failure",
    [
        ("speech", "lost_headers"),
        ("streamed_speech", "lost_headers"),
        ("transcriptions", "lost_headers"),
        ("speech", "truncated"),
        ("transcriptions", "truncated"),
        ("speech", "stop"),
        ("streamed_speech", "stop"),
        ("transcriptions", "stop"),
    ],
)
async def test_audio_post_before_handoff(is_async: bool, method: str, failure: str, disable_retries: bool) -> None:
    endpoint = "speech" if method == "streamed_speech" else method
    attempts = 1 if disable_retries or failure == "stop" else 3
    requests: list[httpx2.Request] = []
    partials: list[httpx2.Response] = []
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []

    def receive(request: httpx2.Request) -> httpx2.Response:
        # MockTransport consumes the whole request before calling the handler.
        requests.append(request)
        if failure == "truncated":
            partials.append(truncated_audio_reply(endpoint))
            return partials[-1]
        if failure == "stop":
            return httpx2.Response(
                429,
                headers={"x-should-retry": "false", "retry-after": "1", "x-request-id": "req_stop"},
                json={"error": {"code": "credit_balance_exhausted", "message": "private error"}},
            )
        raise httpx2.RemoteProtocolError("lost before headers", request=request)

    client = client_for(is_async, receive)
    try:
        observed = client.with_options(on_retry=retries.append, on_call_finished=finished.append)
        if disable_retries:
            observed = observed.with_options(max_retries=0)
        with (
            patch("openai._base_client.anyio.sleep" if is_async else "openai._base_client.time.sleep"),
            pytest.raises(RateLimitError if failure == "stop" else APIConnectionError) as raised,
        ):
            await send_audio(observed, method, [])
    finally:
        await close(client)

    assert [r.headers["x-stainless-retry-count"] for r in requests] == [str(i) for i in range(attempts)]
    (summary,) = finished
    assert (summary.outcome, summary.attempts_sent, summary.retries_sent) == ("error", attempts, attempts - 1)
    assert [e.reason for e in retries] == ["connection"] * (attempts - 1)
    assert summary.call_id and all(e.call_id == summary.call_id for e in retries)
    assert "authorization" not in raised.value.request.headers
    assert all(marker not in repr([*retries, summary]) for marker in ("private", "synthetic-key"))
    if failure == "stop":
        assert isinstance(raised.value, RateLimitError)
        assert (raised.value.code, raised.value.request_id) == ("credit_balance_exhausted", "req_stop")
        assert raised.value.response.headers["retry-after"] == "1"
        assert (summary.stop_reason, summary.status_code, summary.request_id) == ("non_retryable", 429, "req_stop")
    else:
        assert isinstance(raised.value.__cause__, httpx2.RemoteProtocolError)
        assert summary.stop_reason == "retries_exhausted"
        if failure == "lost_headers":
            assert all(e.status_code is None and e.request_id is None for e in [*retries, summary])
        if failure == "truncated":
            assert len(partials) == attempts
            assert all(reply.is_stream_consumed and reply.is_closed for reply in partials)

    for request in requests:
        assert (request.method, request.url.path) == ("POST", f"/v1/audio/{endpoint}")
        assert len(request.content) == int(request.headers["content-length"])
        assert summary.call_id not in request.headers.values()
        if endpoint == "speech":
            assert json.loads(request.content) == {
                "model": "synthetic",
                "input": "private text",
                "voice": "alloy",
                "response_format": "wav",
            }
        else:
            message = email.parser.BytesParser(policy=email.policy.default).parsebytes(
                f"Content-Type: {request.headers['content-type']}\r\n\r\n".encode() + request.content
            )
            assert message.get_content_type() == "multipart/form-data" and not message.defects
            fields = [
                (p.get_param("name", header="content-disposition"), p.get_payload(decode=True))
                for p in message.iter_parts()
            ]
            assert [v for k, v in fields if k == "timestamp_granularities[]"] == [b"word", b"segment"]
            assert ("stream", b"false") in fields and ("file", AUDIO_INPUT) in fields


@pytest.mark.parametrize("is_async", [False, True])
async def test_partial_speech_does_not_replay_after_handoff(is_async: bool) -> None:
    replies: list[httpx2.Response] = []
    finished: list[tuple[CallFinishedEvent, int]] = []
    chunks: list[bytes] = []

    def receive(_request: httpx2.Request) -> httpx2.Response:
        replies.append(truncated_audio_reply("speech"))
        return replies[-1]

    client = client_for(is_async, receive)
    try:
        observed = client.with_options(on_call_finished=lambda event: finished.append((event, len(chunks))))
        with pytest.raises(httpx2.RemoteProtocolError):
            await send_audio(observed, "streamed_speech", chunks)
    finally:
        await close(client)
    (reply,) = replies
    ((summary, chunks_at_handoff),) = finished
    assert chunks_at_handoff == 0
    assert reply.is_closed and chunks == [b"private prefix"]
    assert (summary.outcome, summary.status_code, summary.request_id) == ("success", 200, "req_audio")
    assert (summary.attempts_sent, summary.retries_sent) == (1, 0)
    assert "private" not in repr(summary)


async def test_concurrent_calls_have_independent_attempts() -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    ready = asyncio.Event()

    async def handler(request: httpx2.Request) -> httpx2.Response:
        headers = {"x-request-id": request.url.path.rsplit("/", 1)[-1]}
        if headers["x-request-id"] == "slow" and request.headers.get("x-stainless-retry-count") == "0":
            return httpx2.Response(429, headers={**headers, "retry-after-ms": "1"})
        return httpx2.Response(200, headers=headers, json={})

    async def pause(event: RetryEvent) -> None:
        retries.append(event)
        ready.set()
        await asyncio.wait_for(resume.wait(), timeout=5)

    resume = asyncio.Event()
    async with AsyncOpenAI(
        api_key="synthetic-key",
        base_url=BASE_URL,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler), trust_env=False),
        on_retry=pause,
        on_call_finished=finished.append,
    ) as client:
        first = asyncio.ensure_future(client.models.with_raw_response.retrieve("slow"))
        await asyncio.wait_for(ready.wait(), timeout=5)
        fast_response = await client.models.with_raw_response.retrieve("fast")
        resume.set()
        slow_response = await first

    (retry,) = retries
    fast, slow = finished
    assert fast_response.call_summary is fast
    assert slow_response.call_summary is slow
    assert (fast.request_id, fast.attempts_sent) == ("fast", 1)
    assert (slow.request_id, slow.attempts_sent) == ("slow", 2)
    assert fast.call_id != slow.call_id == retry.call_id


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("observed", [False, True])
async def test_observing_does_not_change_retry_policy(is_async: bool, observed: bool) -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    client = client_for(is_async, lambda _: httpx2.Response(429, headers={"retry-after": "25"}))
    try:
        child = client.with_options(
            max_retries=1,
            on_retry=retries.append if observed else None,
            on_call_finished=finished.append if observed else None,
        )
        with (
            patch.object(child, "_send_request", wraps=child._send_request) as dispatch,
            patch.object(child, "_should_retry", side_effect=lambda response: response.status_code == 429) as policy,
            patch.object(child, "_calculate_retry_timeout", return_value=0.037) as delay,
            patch("openai._base_client.anyio.sleep" if is_async else "openai._base_client.time.sleep") as sleep,
            pytest.raises(RateLimitError),
        ):
            await send(child)
    finally:
        await close(client)
    if not observed:
        assert all("observation" not in call.kwargs for call in dispatch.call_args_list)
    policy.assert_called_once()
    delay.assert_called_once()
    sleep.assert_called_once_with(0.037)
    assert [(event.planned_delay, event.server_delay, event.delay_source) for event in retries] == (
        [(0.037, 25.0, "backoff")] if observed else []
    )
    assert [event.stop_reason for event in finished] == (["retries_exhausted"] if observed else [])


@pytest.mark.parametrize("is_async, native", [(False, False), (True, False), (True, True)])
@pytest.mark.parametrize("observed", [False, True])
@pytest.mark.parametrize(
    "hint, policy, budget, wait",
    [
        ("25", 0.037, 30, 25),
        ("25", 0.037, 10, None),
        ("2", 4, 10, 4),
        ("date", 4, 10, 4),
        ("slow-policy-date", 0.037, 10, 7),
        ("delegated-date", None, 10, 8.999),
        ("extended-seconds", None, 305, None),
        ("extended-ms", None, 305, None),
        ("extended-ms", None, 315, 310),
        ("2", 12, 10, None),
        (None, 0.037, 10, 0.037),
    ],
)
async def test_bounded_rate_limit_uses_the_timeout_policy(
    is_async: bool,
    native: bool,
    observed: bool,
    hint: str | None,
    policy: float | None,
    budget: float,
    wait: float | None,
) -> None:
    now = 0.0
    server_delay = None
    headers = {"x-request-id": "first"}
    if hint in ("date", "slow-policy-date", "delegated-date"):
        server_delay = 2 if hint == "date" else wait
        headers["retry-after"] = email.utils.formatdate(now + (2 if hint == "date" else 9), usegmt=True)
    elif hint in ("extended-seconds", "extended-ms"):
        server_delay = 300
        if hint == "extended-ms":
            headers["retry-after-ms"] = "300000"
        else:
            headers["retry-after"] = "300"
        if native:
            # The default two-minute cap still applies without an explicit budget.
            wait = None
    elif hint is not None:
        server_delay = float(hint)
        headers["retry-after"] = hint
    responses = iter(
        [
            httpx2.Response(429, headers=headers, json={"error": {"code": "rate_limit_exceeded"}}),
            httpx2.Response(200, json={"ok": True}),
        ]
    )
    retries: list[RetryEvent] = []

    def on_retry(event: RetryEvent) -> None:
        nonlocal now
        retries.append(event)
        if hint == "date":
            now += 1
        if hint == "delegated-date":
            now += 2

    def timeout(*args: Any) -> float:
        nonlocal now
        if policy is None:
            delay = default_policy(*args)
            if hint in ("extended-seconds", "extended-ms"):
                return delay + 10
            now += 0.001
            return delay
        if hint == "slow-policy-date":
            now += 2
        return policy

    client = client_for(is_async, lambda _: next(responses)).with_options(on_retry=on_retry if observed else None)
    default_policy = client._calculate_retry_timeout
    try:
        with (
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch.object(client, "_calculate_retry_timeout", side_effect=timeout) as calculate,
            patch("anyio.sleep" if is_async else "openai._base_client.time.sleep") as sleep,
            contextlib.ExitStack() as stack,
        ):
            clock.monotonic.side_effect = clock.time.side_effect = lambda: now
            if native:
                scope = stack.enter_context(anyio.fail_after(budget))
                start = scope.deadline - budget - now
                stack.enter_context(patch("anyio.current_time", side_effect=lambda: start + now))
            else:
                stack.enter_context(rate_limit_retry_budget(budget))
            if wait is None:
                with pytest.raises(RateLimitError) as exc:
                    await send(client)
                assert (exc.value.code, exc.value.request_id) == ("rate_limit_exceeded", "first")
                sleep.assert_not_called()
                assert not retries
            else:
                assert await send(client) == {"ok": True}
                sleep.assert_called_once_with(wait - (2 if observed and hint == "delegated-date" else 0))
                if observed:
                    (retry,) = retries
                    assert retry.server_delay == server_delay
                    assert retry.planned_delay == wait
                    assert retry.delay_source == ("retry-after" if wait == server_delay else "backoff")
            refused_hint = server_delay and (server_delay >= budget or native and server_delay > 120)
            assert calculate.call_count == (0 if refused_hint else 1)
    finally:
        await close(client)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("phase", ["decision", "plan"])
@pytest.mark.parametrize("date", [False, True])
async def test_rate_limit_date_includes_time_spent_planning(is_async: bool, phase: str, date: bool) -> None:
    now = 0.0
    sends: list[float] = []

    def handler(_: httpx2.Request) -> httpx2.Response:
        sends.append(now)
        if len(sends) == 1:
            hint = email.utils.formatdate(9, usegmt=True) if date else "9"
            return httpx2.Response(
                429, headers={"retry-after": hint, "x-request-id": "first"}, json={"error": {"code": "limited"}}
            )
        return httpx2.Response(200, json={"ok": True})

    def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    client = client_for(is_async, handler)
    method = "_http_stop_reason" if phase == "decision" else "_retry_plan"
    original = getattr(client, method)

    def pause(*args: Any, **kwargs: Any) -> Any:
        if phase == "decision" and now == 0:
            sleep(0.06)
        result = original(*args, **kwargs)
        if phase == "plan":
            sleep(0.06)
        return result

    try:
        with (
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch.object(client, method, side_effect=pause),
            patch("anyio.sleep" if is_async else "openai._base_client.time.sleep", side_effect=sleep) as wait,
        ):
            clock.time.side_effect = clock.monotonic.side_effect = lambda: now
            with rate_limit_retry_budget(9.05):
                if date:
                    assert await send(client) == {"ok": True}
                    wait.assert_called_once_with(8.94)
                    assert sends == [0, 9]
                else:
                    with pytest.raises(RateLimitError) as exc:
                        await send(client)
                    assert (exc.value.code, exc.value.request_id) == ("limited", "first")
                    wait.assert_not_called()
                    assert sends == [0]
    finally:
        await close(client)


def test_retry_date_preserves_the_scheduled_delay() -> None:
    retries: list[RetryEvent] = []
    headers = {"retry-after": "Thu, 01 Jan 1970 00:00:25 GMT"}
    client = client_for(False, lambda _: httpx2.Response(429, headers=headers))
    assert isinstance(client, OpenAI)
    with client, patch("openai._base_client.time") as clock, pytest.raises(RateLimitError):
        # The clock keeps moving between the retry decision and the callback.
        clock.time.side_effect = (tick / 100 for tick in range(100))
        client.with_options(max_retries=1, on_retry=retries.append).models.list()
    (event,) = retries
    clock.sleep.assert_called_once_with(event.planned_delay)
    assert event.delay_source == "retry-after"
    assert event.server_delay == event.planned_delay
    assert 24 < event.planned_delay <= 25


def test_interrupted_sync_handoff_closes_stream() -> None:
    response = httpx2.Response(200, stream=httpx2.ByteStream(b"{}"))
    client = client_for(False, lambda _: response)
    assert isinstance(client, OpenAI)

    def interrupt(_: CallFinishedEvent) -> None:
        raise KeyboardInterrupt

    with client, pytest.raises(KeyboardInterrupt):
        with client.with_options(on_call_finished=interrupt).models.with_streaming_response.list():
            pytest.fail("interrupted handoff must not reach the caller")
    assert response.is_closed


async def test_cancelled_async_handoff_closes_stream() -> None:
    response = httpx2.Response(200, stream=httpx2.ByteStream(b"{}"))
    client = client_for(True, lambda _: response)
    assert isinstance(client, AsyncOpenAI)
    entered = asyncio.Event()
    events: list[CallFinishedEvent] = []

    async def finish(event: CallFinishedEvent) -> None:
        events.append(event)
        entered.set()
        await asyncio.Event().wait()

    async def consume() -> None:
        async with client.with_options(on_call_finished=finish).models.with_streaming_response.list():
            pytest.fail("cancelled handoff must not reach the caller")

    async with client:
        task = asyncio.create_task(consume())
        await asyncio.wait_for(entered.wait(), timeout=5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert response.is_closed
        assert len(events) == 1


@pytest.mark.parametrize("is_async", [False, True])
async def test_pagination_starts_a_new_observation(is_async: bool) -> None:
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    cursors: list[str | None] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        cursor = request.url.params.get("after")
        cursors.append(cursor)
        if len(cursors) == 2:
            return httpx2.Response(429, headers={"retry-after-ms": "1"})
        return httpx2.Response(
            200,
            json={"data": [{"id": "b" if cursor else "a"}], "object": "list", "has_more": cursor is None},
        )

    client = client_for(is_async, handle)
    try:
        observed = client.with_options(on_retry=retries.append, on_call_finished=finished.append)
        if isinstance(observed, AsyncOpenAI):
            ids = [file.id async for file in observed.files.list()]
        else:
            ids = [file.id for file in observed.files.list()]
    finally:
        await close(client)
    assert ids == ["a", "b"]
    assert cursors == [None, "a", "a"]
    first, second = finished
    (retry,) = retries
    assert first.call_id != second.call_id == retry.call_id
    assert (first.attempts_sent, second.attempts_sent) == (1, 2)


def test_async_callback_on_sync_client_does_not_leak_coroutine(caplog: pytest.LogCaptureFixture) -> None:
    async def finish(_: CallFinishedEvent) -> None:
        pytest.fail("the sync client should not run an event loop")

    client = client_for(False, lambda _: httpx2.Response(200, json={"object": "list", "data": []}))
    assert isinstance(client, OpenAI)
    with client:
        # An untyped application can pass an async function despite the signature.
        observed = client.with_options(on_call_finished=finish)  # ty: ignore[invalid-argument-type]
        assert observed.models.list().data == []
    assert "AsyncOpenAI" in caplog.text


class _InterruptedBody(httpx2.SyncByteStream, httpx2.AsyncByteStream):
    def __init__(self, error: httpx2.RequestError) -> None:
        self.error = error
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        yield b'{"error":'
        raise self.error

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b'{"error":'
        raise self.error

    def close(self) -> None:
        self.closed = True

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.parametrize("is_async", [False, True])
async def test_custom_send_preserves_buffered_and_streaming_calls(is_async: bool) -> None:
    sizes: list[int | None] = []

    def record(response: httpx2.Response, stream: bool) -> httpx2.Response:
        if stream:
            assert not response.is_stream_consumed
            sizes.append(None)
        else:
            sizes.append(len(response.content))
            assert response.elapsed.total_seconds() >= 0
        return response

    class SyncClient(httpx2.Client):
        @override
        def send(self, request: httpx2.Request, *, stream: bool = False, **kwargs: Any) -> httpx2.Response:
            return record(super().send(request, stream=stream, **kwargs), stream)

    class AsyncClient(httpx2.AsyncClient):
        @override
        async def send(self, request: httpx2.Request, *, stream: bool = False, **kwargs: Any) -> httpx2.Response:
            return record(await super().send(request, stream=stream, **kwargs), stream)

    payload = b'{"object":"list","data":[]}'
    transport = httpx2.MockTransport(lambda _: httpx2.Response(200, stream=httpx2.ByteStream(payload)))
    finished: list[CallFinishedEvent] = []
    if is_async:
        client: OpenAI | AsyncOpenAI = AsyncOpenAI(
            api_key="synthetic-key", base_url=BASE_URL, http_client=AsyncClient(transport=transport, trust_env=False)
        )
    else:
        client = OpenAI(
            api_key="synthetic-key", base_url=BASE_URL, http_client=SyncClient(transport=transport, trust_env=False)
        )

    try:
        client = client.with_options(on_call_finished=finished.append)
        if isinstance(client, AsyncOpenAI):
            raw = await client.models.with_raw_response.list()
        else:
            raw = client.models.with_raw_response.list()
        assert raw.http_response.content == payload
        assert raw.http_response.is_closed
        assert raw.parse().data == []
        assert raw.call_summary is finished[0]
        assert sizes == [len(payload)]
        if isinstance(client, AsyncOpenAI):
            async with client.models.with_streaming_response.list() as streamed:
                assert await streamed.read() == payload
        else:
            with client.models.with_streaming_response.list() as streamed:
                assert streamed.read() == payload
    finally:
        await close(client)

    assert sizes == [len(payload), None]


@pytest.mark.parametrize("decorated", [False, True])
def test_instrumented_send_can_read_buffered_content(monkeypatch: pytest.MonkeyPatch, decorated: bool) -> None:
    original = httpx2.Client.send
    payload = b'{"object":"list","data":[]}'

    def instrumented(client: httpx2.Client, request: httpx2.Request, **kwargs: Any) -> httpx2.Response:
        response = original(client, request, **kwargs)
        assert response.content == payload
        return response

    monkeypatch.setattr(httpx2.Client, "send", wraps(original)(instrumented) if decorated else instrumented)
    transport = httpx2.MockTransport(lambda _: httpx2.Response(200, stream=httpx2.ByteStream(payload)))
    with OpenAI(api_key="synthetic-key", base_url=BASE_URL, http_client=httpx2.Client(transport=transport)) as client:
        assert client.models.list().data == []


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("observe", [False, True])
@pytest.mark.parametrize(
    "status, headers, reason, budget",
    [
        (429, {"x-should-retry": "false", "retry-after-ms": "1"}, "non_retryable", 2),
        (429, {"x-should-retry": "false", "Retry-After": "180"}, "non_retryable", 2),
        (503, {"x-should-retry": "false", "retry-after-ms": "1"}, "non_retryable", 2),
        (429, {"Retry-After": "180"}, "retry_delay_exceeded", 2),
        (429, {"retry-after-ms": "180000"}, "retry_delay_exceeded", 2),
        (429, {"retry-after-ms": "NaN", "Retry-After": "121"}, "retry_delay_exceeded", 2),
        (429, {"Retry-After": "1"}, "retries_exhausted", 0),
    ],
)
@pytest.mark.parametrize("timeout", [False, True])
async def test_stop_survives_incomplete_error_body(
    is_async: bool, observe: bool, status: int, headers: dict[str, str], reason: str, budget: int, timeout: bool
) -> None:
    error = httpx2.ReadTimeout("synthetic timeout") if timeout else httpx2.RemoteProtocolError("incomplete body")
    body = _InterruptedBody(error)
    sends = 0
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []

    def handler(_: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1:
            return httpx2.Response(status, headers={**headers, "x-request-id": "first"}, stream=body)
        return httpx2.Response(200, json={})

    client = client_for(is_async, handler).with_options(max_retries=budget)
    try:
        if observe:
            client = client.with_options(on_retry=retries.append, on_call_finished=finished.append)
        with (
            patch("openai._base_client.anyio.sleep" if is_async else "openai._base_client.time.sleep") as sleep,
            pytest.raises(APITimeoutError if timeout else APIConnectionError) as caught,
        ):
            await send(client)
    finally:
        await close(client)

    assert caught.value.__cause__ is error
    assert sends == 1 and body.closed
    sleep.assert_not_called()
    assert not retries
    if observe:
        (summary,) = finished
        assert (summary.attempts_sent, summary.retries_sent, summary.total_wait) == (1, 0, 0)
        assert (summary.status_code, summary.request_id) == (status, "first")
        assert (summary.outcome, summary.stop_reason) == ("error", reason)


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("observe", [False, True])
@pytest.mark.parametrize("timeout", [False, True])
@pytest.mark.parametrize(
    "status, headers, delay, source",
    [
        (200, {}, 0.5, "backoff"),
        (503, {}, 0.5, "backoff"),
        (429, {"Retry-After": "120"}, 120, "retry-after"),
        (429, {"retry-after-ms": "120000", "Retry-After": "180"}, 120, "retry-after-ms"),
        (429, {"retry-after-ms": "250", "Retry-After": "10"}, 0.25, "retry-after-ms"),
        (429, {"retry-after-ms": "invalid", "Retry-After": "2"}, 2, "retry-after"),
        (429, {"retry-after-ms": "-1", "Retry-After": "2"}, 2, "retry-after"),
        (503, {"retry-after-ms": "-1e-400", "Retry-After": "2"}, 2, "retry-after"),
        (429, {"retry-after-ms": "1_0"}, 0.01, "retry-after-ms"),
    ],
)
async def test_incomplete_body_without_stop_can_still_recover(
    is_async: bool, observe: bool, timeout: bool, status: int, headers: dict[str, str], delay: float, source: str
) -> None:
    body = _InterruptedBody(httpx2.ReadTimeout("timeout") if timeout else httpx2.RemoteProtocolError("incomplete body"))
    responses = iter(
        [
            httpx2.Response(status, headers={**headers, "x-request-id": "first"}, stream=body),
            httpx2.Response(200, headers={"x-request-id": "last"}, json={"ok": True}),
        ]
    )
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    client = client_for(is_async, lambda _: next(responses))
    try:
        if observe:
            client = client.with_options(on_retry=retries.append, on_call_finished=finished.append)
        with (
            patch("openai._base_client.random", return_value=0),
            patch("openai._base_client.anyio.sleep" if is_async else "openai._base_client.time.sleep") as sleep,
        ):
            assert await send(client) == {"ok": True}
    finally:
        await close(client)

    assert body.closed
    sleep.assert_called_once_with(delay)
    if observe:
        (retry,) = retries
        assert retry.reason == ("timeout" if timeout else "connection")
        assert (retry.status_code, retry.request_id) == (status, "first")
        assert (retry.planned_delay, retry.delay_source) == (delay, source)
        assert retry.server_delay == (None if source == "backoff" else delay)
        (summary,) = finished
        assert (summary.attempts_sent, summary.status_code, summary.request_id) == (2, 200, "last")


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("stage", ["auth", "backoff", "late", "recover", "no_hint", "unbounded"])
async def test_rate_limit_deadline_survives_token_timeout_before_dispatch(is_async: bool, stage: str) -> None:
    now = 0.0
    tokens = 0
    sends = 0
    retries: list[RetryEvent] = []
    finished: list[CallFinishedEvent] = []
    body = {"error": {"code": "rate_limit_exceeded", "message": "try later"}}

    def token() -> str:
        nonlocal tokens, now
        tokens += 1
        if tokens == 2:
            now += {"auth": 7, "backoff": 5.5, "no_hint": 11, "unbounded": 11}.get(stage, 0)
            raise httpx2.ReadTimeout("synthetic token timeout")
        return "synthetic"

    def handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == 1:
            headers = {"x-request-id": "limited"}
            if stage not in ("no_hint", "unbounded"):
                headers["retry-after"] = "4"
            return httpx2.Response(429, headers=headers, json=body)
        return httpx2.Response(200, headers={"x-request-id": "success"}, json={})

    def sleep(delay: float) -> None:
        nonlocal now
        now += delay + (7 if stage == "late" and tokens == 2 else 0)

    identity = WorkloadIdentity(
        identity_provider_id="idp_example",
        service_account_id="sa_example",
        provider={"token_type": "jwt", "get_token": lambda: "synthetic"},
    )
    transport = httpx2.MockTransport(handler)
    client = (
        AsyncOpenAI(workload_identity=identity, http_client=httpx2.AsyncClient(transport=transport, trust_env=False))
        if is_async
        else OpenAI(workload_identity=identity, http_client=httpx2.Client(transport=transport, trust_env=False))
    )
    try:
        observed = client.with_options(max_retries=2, on_retry=retries.append, on_call_finished=finished.append)
        with (
            patch.object(WorkloadIdentityAuth, "get_token", side_effect=token),
            patch("openai._retry.time", wraps=time) as clock,
            patch("openai._base_client.time", clock),
            patch("openai._base_client.random", return_value=0.0),
            patch("anyio.sleep", side_effect=sleep),
        ):
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = sleep
            with rate_limit_retry_budget(10) if stage != "unbounded" else contextlib.nullcontext():
                if stage in ("recover", "unbounded"):
                    await send(observed)
                else:
                    with pytest.raises(RateLimitError) as error:
                        await send(observed)
                    assert error.value.response.json() == body
                    assert (error.value.code, error.value.request_id) == ("rate_limit_exceeded", "limited")
    finally:
        await close(client)
    first_delay = 0.5 if stage in ("no_hint", "unbounded") else 4
    assert [retry.planned_delay for retry in retries] == (
        [first_delay] if stage in ("auth", "backoff", "no_hint") else [first_delay, 1]
    )
    (end,) = finished
    assert (end.attempts_sent, end.retries_sent) == (sends, sends - 1)
    if stage in ("recover", "unbounded"):
        assert (sends, end.status_code, end.request_id, end.outcome) == (2, 200, "success", "success")
    else:
        assert (sends, end.status_code, end.request_id, end.stop_reason) == (1, 429, "limited", "retry_delay_exceeded")
