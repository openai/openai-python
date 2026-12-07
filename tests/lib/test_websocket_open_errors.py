from __future__ import annotations

import ssl
import gzip
import socket
import asyncio
from typing import Any, AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import Mock, AsyncMock

import httpx2
import pytest
from websockets import exceptions
from websockets.http11 import MAX_BODY_SIZE, Response
from websockets.exceptions import InvalidStatus, InvalidHandshake, InvalidHeaderValue, ConnectionClosedError
from websockets.datastructures import Headers, MultipleValuesError

import openai

from .test_websocket_redirects import RESOURCES, options, resource, unexpected_http
from .test_azure_websocket_redirects import azure_options


@pytest.fixture(autouse=True)
def no_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("no_proxy", "*")
    monkeypatch.setenv("NO_PROXY", "*")


async def open_socket(mode: str, base: str, name: str = "responses", **kwargs: Any) -> None:
    azure = name.startswith("azure.")
    name = name.removeprefix("azure.")
    config = azure_options(base, bearer=False) if azure else {"api_key": "fake-key", "websocket_base_url": base}

    def manager(client: Any) -> Any:
        params = {"model": "fake-model"} if azure else options(client, name)
        return resource(client, name).connect(**params, extra_query={"token": "fake-query"}, **kwargs)

    def sync() -> None:
        cls = openai.AzureOpenAI if azure else openai.OpenAI
        with cls(**config, http_client=httpx2.Client(transport=httpx2.MockTransport(unexpected_http))) as client:
            with manager(client):
                pytest.fail("Unexpected connection")

    if mode == "sync":
        await asyncio.to_thread(sync)
    else:
        cls = openai.AsyncAzureOpenAI if azure else openai.AsyncOpenAI
        async with cls(
            **config, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(unexpected_http))
        ) as client:
            async with manager(client):
                pytest.fail("Unexpected connection")


@asynccontextmanager
async def rejecting_server(reply: bytes) -> AsyncIterator[str]:
    attempts = 0

    async def reject(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal attempts
        attempts += 1
        try:
            await reader.readuntil(b"\r\n\r\n")
            writer.write(reply)
            await writer.drain()
        finally:
            writer.close()

    async with await asyncio.start_server(reject, "127.0.0.1", 0) as server:
        yield f"127.0.0.1:{server.sockets[0].getsockname()[1]}"
    assert attempts == 1


async def reject_open(mode: str, name: str, reply: bytes, *, proxy: bool = False) -> openai.APIError:
    async with rejecting_server(reply) as host:
        connection_options: dict[str, Any] = {"use_sdk_errors": True}
        if proxy:
            connection_options["proxy"] = f"http://{host}"
        with pytest.raises(openai.APIError) as caught:
            await open_socket(
                mode,
                "ws://origin.test" if proxy else f"ws://{host}",
                name,
                websocket_connection_options=connection_options,
            )
    return caught.value


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("name", [*RESOURCES, "azure.realtime", "azure.beta.realtime"])
@pytest.mark.parametrize(
    "kwargs", [{}, {"websocket_connection_options": {"use_sdk_errors": False}}], ids=["default", "disabled"]
)
async def test_native_upgrade_error(mode: str, name: str, kwargs: dict[str, Any]) -> None:
    async with rejecting_server(b"HTTP/1.1 503 Unavailable\r\nContent-Length: 0\r\n\r\n") as host:
        with pytest.raises(InvalidStatus) as caught:
            await open_socket(mode, f"ws://{host}", name, **kwargs)
    assert caught.value.response.status_code == 503


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("name", [*RESOURCES, "azure.realtime", "azure.beta.realtime"])
async def test_rejected_upgrade(mode: str, name: str) -> None:
    body = b'{"error":{"message":"Unavailable","code":"busy","param":"fake-private"}}'
    reply = (
        b"HTTP/1.1 503 Service Unavailable\r\nX-Request-Id: req_fake\r\nRetry-After: 2\r\n"
        b"X-Trace: one\r\nX-Trace: two\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body
    )
    err = await reject_open(mode, name, reply)
    assert isinstance(err, openai.InternalServerError)
    assert isinstance(err.__cause__, InvalidStatus)
    assert err.status_code == 503
    assert err.request_id == "req_fake"
    assert err.response.headers["retry-after"] == "2"
    assert err.response.headers.get_list("x-trace") == ["one", "two"]
    assert err.response.content == body
    assert err.code == "busy"
    assert err.param == "fake-private"
    assert str(err) == "Error code: 503 - Unavailable"
    assert err.response.request is err.request
    assert err.request.method == "GET"
    assert not err.request.url.query
    assert not {"authorization", "cookie", "api-key", "x-custom"}.intersection(err.request.headers)


def test_all_status_classes_match_http(client: openai.OpenAI, monkeypatch: pytest.MonkeyPatch) -> None:
    # Catch new status-specific subclasses added by the generated HTTP client.
    request = httpx2.Request("GET", "https://origin.test")
    ws = client.with_options(websocket_base_url="ws://127.0.0.1")
    transport = Mock()
    monkeypatch.setattr(socket, "create_connection", transport)
    for status in range(400, 600):
        http = client._make_status_error_from_response(httpx2.Response(status, request=request))
        transport.side_effect = InvalidStatus(Response(status, "Error", Headers()))
        with pytest.raises(openai.APIStatusError) as caught:
            ws.responses.connect(websocket_connection_options={"use_sdk_errors": True}).enter()
        assert type(caught.value) is type(http), status


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("status", [400, 401, 403, 404, 409, 418, 422, 429, 500, 502, 504])
async def test_status_error_matches_http(client: openai.OpenAI, mode: str, status: int) -> None:
    body = b"private diagnostic" if status != 500 else b""
    http = client._make_status_error_from_response(
        httpx2.Response(status, content=body, request=httpx2.Request("GET", "https://origin.test"))
    )
    reply = f"HTTP/1.1 {status} Error\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body
    err = await reject_open(mode, "responses", reply)
    assert type(err) is type(http)
    assert err.body == http.body
    assert str(err) == str(http)


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("size", [MAX_BODY_SIZE, MAX_BODY_SIZE + 1], ids=["at-limit", "over-limit"])
async def test_compressed_error_body(mode: str, size: int) -> None:
    body = b'{"error":{"message":"Unavailable"}}'.ljust(size)
    compressed = gzip.compress(body)
    reply = (
        b"HTTP/1.1 503 Service Unavailable\r\nContent-Encoding: gzip\r\nX-Request-Id: req_fake\r\n"
        b"Retry-After: 2\r\nContent-Length: " + str(len(compressed)).encode() + b"\r\n\r\n" + compressed
    )
    err = await reject_open(mode, "responses", reply)
    assert isinstance(err, openai.InternalServerError)
    assert isinstance(err.__cause__, InvalidStatus)
    assert err.status_code == 503
    assert err.request_id == "req_fake"
    assert err.response.headers["retry-after"] == "2"
    assert err.response.headers["content-encoding"] == "gzip"
    assert err.response.content == (body if size <= MAX_BODY_SIZE else b"")
    assert str(err) == ("Error code: 503 - Unavailable" if size <= MAX_BODY_SIZE else "Error code: 503")


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_invalid_content_encoding_preserves_status(mode: str) -> None:
    reply = b"HTTP/1.1 502 Bad Gateway\r\nContent-Encoding: gzip\r\nContent-Length: 4\r\nX-Trace: \xff\r\n\r\noops"
    err = await reject_open(mode, "responses", reply)
    assert isinstance(err, openai.InternalServerError)
    assert err.status_code == 502
    assert (b"X-Trace", b"\xff") in err.response.headers.raw
    assert isinstance(err.__cause__, InvalidStatus)


@pytest.mark.skipif(not hasattr(exceptions, "InvalidProxyStatus"), reason="Proxy support requires websockets 15")
@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_proxy_rejection_is_a_connection_error(mode: str) -> None:
    reply = b"HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n"
    err = await reject_open(mode, "responses", reply, proxy=True)
    assert type(err) is openai.APIConnectionError
    assert isinstance(err.__cause__, exceptions.InvalidProxyStatus)


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize(
    "reply",
    [
        b"",
        b"not an HTTP response\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n",
        b"HTTP/1.1 503 Error\r\nTransfer-Encoding: bogus\r\n\r\n",
        b"HTTP/1.1 503 Error\r\nContent-Length: 2\r\nContent-Length: 4\r\n\r\nnope",
        b"HTTP/1.1 101 Switching Protocols\r\nConnection: close\r\n\r\n",
        b"HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Accept: bad\r\n\r\n",
    ],
    ids=["eof", "malformed", "no-switch", "bad-transfer", "duplicate-length", "missing-upgrade", "wrong-accept"],
)
async def test_handshake_failure(mode: str, reply: bytes) -> None:
    err = await reject_open(mode, "responses", reply)
    assert type(err) is openai.APIConnectionError
    assert isinstance(
        err.__cause__,
        (ConnectionError, EOFError, ValueError, NotImplementedError, MultipleValuesError, InvalidHandshake),
    )


def fail_transport(monkeypatch: pytest.MonkeyPatch, mode: str, exc: BaseException) -> None:
    if mode == "sync":
        monkeypatch.setattr(socket, "create_connection", Mock(side_effect=exc))
    else:
        monkeypatch.setattr(asyncio.get_running_loop(), "create_connection", AsyncMock(side_effect=exc))


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize(
    "failure",
    [
        TimeoutError(),
        asyncio.TimeoutError(),
        socket.gaierror(),
        ConnectionRefusedError(),
        ConnectionResetError(),
        ssl.SSLError(),
        ConnectionClosedError(None, None),
    ],
    ids=type,
)
async def test_network_failure(monkeypatch: pytest.MonkeyPatch, mode: str, failure: Exception) -> None:
    fail_transport(monkeypatch, mode, failure)
    timeout = isinstance(failure, (TimeoutError, asyncio.TimeoutError))
    with pytest.raises((TimeoutError, asyncio.TimeoutError) if timeout else type(failure)):
        await open_socket(mode, "ws://127.0.0.1")

    expected = openai.APITimeoutError if timeout else openai.APIConnectionError
    reconnect = Mock()
    with pytest.raises(expected) as caught:
        await open_socket(
            mode,
            "ws://fake-user:fake-password@127.0.0.1",
            websocket_connection_options={"use_sdk_errors": True},
            on_reconnecting=reconnect,
            max_retries=2,
        )
    assert type(caught.value) is expected
    assert isinstance(caught.value.__cause__, (TimeoutError, asyncio.TimeoutError) if timeout else type(failure))
    assert str(caught.value.request.url) == "ws://127.0.0.1/responses"
    reconnect.assert_not_called()


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize(
    "exc", [ValueError("caller"), TypeError("caller"), NotImplementedError(), InvalidHeaderValue("X-Custom", "bad")]
)
async def test_caller_error(monkeypatch: pytest.MonkeyPatch, mode: str, exc: Exception) -> None:
    fail_transport(monkeypatch, mode, exc)
    with pytest.raises(type(exc)) as caught:
        await open_socket(mode, "ws://127.0.0.1", websocket_connection_options={"use_sdk_errors": True})
    assert caught.value is exc


async def test_cancel_open(monkeypatch: pytest.MonkeyPatch) -> None:
    fail_transport(monkeypatch, "async", asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await open_socket("async", "ws://127.0.0.1", websocket_connection_options={"use_sdk_errors": True})
