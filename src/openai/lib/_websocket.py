from __future__ import annotations

import asyncio
from typing import Any, Generator
from traceback import walk_tb
from contextlib import contextmanager
from typing_extensions import override

import httpx2
from websockets.uri import parse_uri
from websockets.sync import client as sync_client
from websockets.http11 import MAX_BODY_SIZE
from websockets.version import version as websockets_version
from websockets.exceptions import InvalidStatus, SecurityError, ConnectionClosed, InvalidHandshake, InvalidHeaderValue
from websockets.sync.client import ClientConnection as SyncWebSocketConnection
from websockets.asyncio.client import ClientConnection as AsyncWebSocketConnection, connect
from websockets.datastructures import MultipleValuesError

from .. import _exceptions
from .._utils import is_mapping
from .._base_client import BaseClient

__all__ = ["_WebSocketConnect", "_connect_sync", "_recv_bytes"]

# Switch to SDK errors by default in v4.
_DEFAULT_USE_SDK_ERRORS = False


# The transport has no OpenAI client instance. Use the SDK exception classes'
# status codes and the HTTP client's response parser for rejected upgrades.
_STATUS_ERRORS: dict[int, type[_exceptions.APIStatusError]] = {
    error.status_code: error
    for error in (
        _exceptions.BadRequestError,
        _exceptions.AuthenticationError,
        _exceptions.PermissionDeniedError,
        _exceptions.NotFoundError,
        _exceptions.ConflictError,
        _exceptions.UnprocessableEntityError,
        _exceptions.RateLimitError,
    )
}


def _open_request(uri: str) -> httpx2.Request:
    # Never copy credentials, additional headers or query parameters into diagnostics.
    return httpx2.Request("GET", httpx2.URL(uri).copy_with(userinfo=b"", query=None, fragment=None))


def _status_error(uri: str, exc: InvalidStatus) -> _exceptions.APIStatusError:
    handshake = exc.response
    # Preserve duplicates. Older websockets releases decode non-ASCII bytes with surrogateescape.
    headers = [(k.encode("ascii"), v.encode("latin-1", "surrogateescape")) for k, v in handshake.headers.raw_items()]
    request = _open_request(uri)
    status = handshake.status_code
    # websockets limits the wire body. Read one extra decoded byte to detect overflow.
    encoded = httpx2.Response(status, headers=headers, stream=httpx2.ByteStream(bytes(handshake.body or b"")))
    try:
        decoded = next(encoded.iter_bytes(chunk_size=MAX_BODY_SIZE + 1), b"")
    except httpx2.DecodingError:
        decoded = b""
    finally:
        encoded.close()

    response = httpx2.Response(status, content=decoded if len(decoded) <= MAX_BODY_SIZE else b"", request=request)
    # Restore the original headers after construction to avoid decoding the body twice.
    response.headers = encoded.headers
    message, body = BaseClient._parse_status_error_response(response)
    error = _exceptions.InternalServerError if status >= 500 else _STATUS_ERRORS.get(status, _exceptions.APIStatusError)
    return error(message, response=response, body=body.get("error", body) if is_mapping(body) else body)


@contextmanager
def _open_errors(uri: str, *, use_sdk_errors: bool) -> Generator[None, None, None]:
    if not use_sdk_errors:
        yield
        return

    try:
        yield
    except (TimeoutError, asyncio.TimeoutError) as exc:
        raise _exceptions.APITimeoutError(request=_open_request(uri)) from exc
    except InvalidStatus as exc:
        if 300 <= exc.response.status_code < 400:
            raise  # Preserve redirect handling.
        if 400 <= exc.response.status_code < 600:
            raise _status_error(uri, exc) from exc
        # Even a 200 is a failed handshake. Only a 101 switches protocols.
        raise _exceptions.APIConnectionError(request=_open_request(uri)) from exc
    except SecurityError:
        raise
    except (OSError, EOFError, ConnectionClosed, InvalidHandshake) as exc:
        # Invalid outgoing headers are caller errors. A bad Accept value comes from the server.
        if isinstance(exc, InvalidHeaderValue) and exc.name.lower() != "sec-websocket-accept":
            raise
        raise _exceptions.APIConnectionError(request=_open_request(uri)) from exc
    except (ValueError, NotImplementedError, MultipleValuesError) as exc:
        # websockets 13 exposes HTTP parser errors directly. Do not convert bad
        # options, invalid URIs, or exceptions from caller-supplied callbacks.
        if not websockets_version.startswith("13.") or not any(
            frame.f_globals.get("__name__") == "websockets.http11" for frame, _ in walk_tb(exc.__traceback__)
        ):
            raise
        raise _exceptions.APIConnectionError(request=_open_request(uri)) from exc


if hasattr(sync_client, "reconnect"):
    # websockets 17.1 introduced redirects in the synchronous handshake.
    class _SyncWebSocketConnect(sync_client.reconnect):
        @override
        def process_redirect(self, exc: Exception) -> Exception:
            return exc

    def _open_sync(uri: str, **options: Any) -> SyncWebSocketConnection:
        # 'legacy' selects the return type of websockets.connect(). The SDK always
        # takes ownership of an open socket and closes it on replacement or exit.
        options.pop("legacy", None)
        return _SyncWebSocketConnect(uri, **options).__enter__()
else:
    _open_sync = sync_client.connect


def _connect_sync(
    uri: str, *, use_sdk_errors: bool = _DEFAULT_USE_SDK_ERRORS, **options: Any
) -> SyncWebSocketConnection:
    with _open_errors(uri, use_sdk_errors=use_sdk_errors):
        return _open_sync(uri, **options)


def _recv_bytes(connection: SyncWebSocketConnection) -> bytes:
    if not websockets_version.startswith("13."):
        return connection.recv(decode=False)
    # websockets 13 decodes text frames unconditionally in its sync API.
    # Re-encoding preserves their wire bytes; binary messages are already bytes.
    message = connection.recv()
    return message.encode("utf-8") if isinstance(message, str) else message


class _WebSocketConnect(connect):
    """Keep WebSocket authentication on the original origin."""

    _redirect_error_message = "Cross-origin WebSocket redirects are not allowed"

    def __init__(self, uri: str, *, use_sdk_errors: bool = _DEFAULT_USE_SDK_ERRORS, **options: Any) -> None:
        # websockets 13.0 doesn't retain the URI on the connector.
        self._open_uri = uri
        self._use_sdk_errors = use_sdk_errors
        super().__init__(uri, **options)

    @override
    def __await__(self) -> Generator[Any, None, AsyncWebSocketConnection]:
        with _open_errors(self._open_uri, use_sdk_errors=self._use_sdk_errors):
            return (yield from super().__await__())

    @override
    def process_redirect(self, exc: Exception) -> Exception | str:
        uri_or_exc = super().process_redirect(exc)
        if isinstance(uri_or_exc, str):
            current = parse_uri(self.uri)
            target = parse_uri(uri_or_exc)
            if (current.secure, current.host, current.port) != (target.secure, target.host, target.port):
                return SecurityError(self._redirect_error_message)
        return uri_or_exc
