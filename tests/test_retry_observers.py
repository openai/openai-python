from __future__ import annotations

import json
import asyncio
import inspect
import contextlib
import email.parser
import email.policy
import collections.abc
import concurrent.futures
from typing import Any, Callable, get_args, get_type_hints
from functools import wraps
from dataclasses import FrozenInstanceError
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
    RateLimitError,
    APITimeoutError,
    CallFinishedEvent,
    APIConnectionError,
)
from openai.auth import WorkloadIdentity, WorkloadIdentityAuth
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
    transport = httpx2.MockTransport(lambda _request: httpx2.Response(429))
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
