# Note: initially copied from https://github.com/florimondmanca/httpx-sse/blob/master/src/httpx_sse/_decoders.py
from __future__ import annotations

import json
import inspect
from types import TracebackType
from typing import TYPE_CHECKING, Any, Generic, TypeVar, Callable, Iterator, Optional, Awaitable, AsyncIterator, cast
from functools import cached_property
from contextlib import AsyncExitStack, suppress
from typing_extensions import Self, Protocol, TypeGuard, override, get_origin, runtime_checkable

import httpx2

from ._utils import is_mapping, extract_type_var_from_base
from ._httpx2 import request_exceptions, timeout_exceptions
from ._exceptions import APIError, APITimeoutError, APIConnectionError
from ._streaming_cleanup import drain_response_async

if TYPE_CHECKING:
    from ._client import OpenAI, AsyncOpenAI
    from ._models import FinalRequestOptions


_T = TypeVar("_T")


def _stream_options(options: FinalRequestOptions | None) -> FinalRequestOptions | None:
    # Default SSE decoding needs neither the request body nor the other
    # request options. A long-lived stream could otherwise pin a second
    # copy of a large input alongside response.request.content.
    if options is not None and options.stream_mode == "legacy" and not options.synthesize_event_and_data:
        return None
    return options


class Stream(Generic[_T]):
    """Provides the core interface to iterate over a synchronous stream response."""

    response: httpx2.Response
    _options: Optional[FinalRequestOptions] = None
    _decoder: SSEBytesDecoder

    def __init__(
        self,
        *,
        cast_to: type[_T],
        response: httpx2.Response,
        client: OpenAI,
        options: Optional[FinalRequestOptions] = None,
    ) -> None:
        self.response = response
        self._cast_to = cast_to
        self._client = client
        self._options = _stream_options(options) if type(self) is Stream else options
        self._decoder = client._make_sse_decoder()

    @cached_property
    def _iterator(self) -> Iterator[_T]:
        return self.__stream__()

    def __next__(self) -> _T:
        return self._iterator.__next__()

    def __iter__(self) -> Iterator[_T]:
        for item in self._iterator:
            yield item

    def _iter_events(self) -> Iterator[ServerSentEvent]:
        return self._read_events(self.response, self._decoder)

    @staticmethod
    def _read_events(response: httpx2.Response, decoder: SSEBytesDecoder) -> Iterator[ServerSentEvent]:
        try:
            yield from decoder.iter_bytes(response.iter_bytes())
        except timeout_exceptions() as err:
            raise APITimeoutError(request=response.request) from err
        except request_exceptions() as err:
            raise APIConnectionError(request=response.request) from err

    def __stream__(self) -> Iterator[_T]:
        # A paused generator must not own the Stream that owns it. Otherwise
        # large requests and decoded events survive until cyclic GC runs.
        return self._stream_events(self._iter_events(), self.response, self._client, self._cast_to, self._options)

    @staticmethod
    def _stream_events(
        iterator: Iterator[ServerSentEvent],
        response: httpx2.Response,
        client: OpenAI,
        cast_to: type[_T],
        options: FinalRequestOptions | None,
    ) -> Iterator[_T]:
        process_data = client._process_response_data
        legacy = options is None or options.stream_mode == "legacy"

        try:
            for sse in iterator:
                if sse.data.startswith("[DONE]"):
                    break

                # we have to special case the Assistants `thread.` events since we won't have an "event" key in the data
                if legacy and sse.event and sse.event.startswith("thread."):
                    data = sse.json()

                    if sse.event == "error" and is_mapping(data) and data.get("error"):
                        message = None
                        error = data.get("error")
                        if is_mapping(error):
                            message = error.get("message")
                        if not message or not isinstance(message, str):
                            message = "An error occurred during streaming"

                        raise APIError(
                            message=message,
                            request=response.request,
                            body=data["error"],
                        )

                    yield process_data(data={"data": data, "event": sse.event}, cast_to=cast_to, response=response)
                else:
                    data = sse.json()
                    if legacy and is_mapping(data) and data.get("error"):
                        message = None
                        error = data.get("error")
                        if is_mapping(error):
                            message = error.get("message")
                        if not message or not isinstance(message, str):
                            message = "An error occurred during streaming"

                        raise APIError(
                            message=message,
                            request=response.request,
                            body=data["error"],
                        )

                    yield process_data(
                        data={"data": data, "event": sse.event}
                        if options is not None and options.synthesize_event_and_data
                        else data,
                        cast_to=cast_to,
                        response=response,
                    )
                # Do not retain the previous raw event and its JSON while
                # waiting for the next one to be read and decoded.
                del sse, data
        finally:
            # Ensure the response is closed even if the consumer doesn't read all data
            response.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """
        Close the response and release the connection.

        Automatically called if the response body is read to completion.
        """
        self.response.close()


class AsyncStream(Generic[_T]):
    """Provides the core interface to iterate over an asynchronous stream response."""

    response: httpx2.Response
    _options: Optional[FinalRequestOptions] = None
    _decoder: SSEDecoder | SSEBytesDecoder

    def __init__(
        self,
        *,
        cast_to: type[_T],
        response: httpx2.Response,
        client: AsyncOpenAI,
        options: Optional[FinalRequestOptions] = None,
    ) -> None:
        self.response = response
        self._cast_to = cast_to
        self._client = client
        self._options = _stream_options(options) if type(self) is AsyncStream else options
        self._decoder = client._make_sse_decoder()
        self._iterator = self.__stream__()

    async def __anext__(self) -> _T:
        return await self._iterator.__anext__()

    async def __aiter__(self) -> AsyncIterator[_T]:
        async for item in self._iterator:
            yield item

    async def _iter_events(self) -> AsyncIterator[ServerSentEvent]:
        async with AsyncExitStack() as cleanup:
            try:
                chunks = self.response.aiter_bytes()
                cleanup.push_async_callback(_close_paused, chunks)
                events = self._decoder.aiter_bytes(chunks)
                cleanup.push_async_callback(_close_paused, events)
                async for sse in events:
                    yield sse
                    del sse
            except timeout_exceptions() as err:
                raise APITimeoutError(request=self.response.request) from err
            except request_exceptions() as err:
                raise APIConnectionError(request=self.response.request) from err

    async def __stream__(self) -> AsyncIterator[_T]:
        cast_to = cast(Any, self._cast_to)
        response = self.response
        process_data = self._client._process_response_data
        iterator = self._iter_events()
        legacy = self._options is None or self._options.stream_mode == "legacy"

        failed = False
        try:
            async for sse in iterator:
                if sse.data.startswith("[DONE]"):
                    # HTTP/1.1 needs the remaining body consumed for connection reuse.
                    # HTTP/2 can close this stream and keep the connection, so draining
                    # it would add unnecessary latency after [DONE].
                    if response.http_version == "HTTP/1.1":
                        await drain_response_async(response)
                    break

                # we have to special case the Assistants `thread.` events since we won't have an "event" key in the data
                if legacy and sse.event and sse.event.startswith("thread."):
                    data = sse.json()

                    if sse.event == "error" and is_mapping(data) and data.get("error"):
                        message = None
                        error = data.get("error")
                        if is_mapping(error):
                            message = error.get("message")
                        if not message or not isinstance(message, str):
                            message = "An error occurred during streaming"

                        raise APIError(
                            message=message,
                            request=self.response.request,
                            body=data["error"],
                        )

                    yield process_data(data={"data": data, "event": sse.event}, cast_to=cast_to, response=response)
                else:
                    data = sse.json()
                    if legacy and is_mapping(data) and data.get("error"):
                        message = None
                        error = data.get("error")
                        if is_mapping(error):
                            message = error.get("message")
                        if not message or not isinstance(message, str):
                            message = "An error occurred during streaming"

                        raise APIError(
                            message=message,
                            request=self.response.request,
                            body=data["error"],
                        )

                    yield process_data(
                        data={"data": data, "event": sse.event}
                        if self._options is not None and self._options.synthesize_event_and_data
                        else data,
                        cast_to=cast_to,
                        response=response,
                    )
                # Do not retain the previous raw event and its JSON while
                # waiting for the next one to be read and decoded.
                del sse, data
        except BaseException as exc:
            # Explicit close injects GeneratorExit and must still report transport errors.
            failed = not isinstance(exc, GeneratorExit)
            raise
        finally:
            try:
                await _close_stream(iterator, response)
            except _close_errors():
                if not failed:
                    raise

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await _finish_async_stream(self.close, exc)

    async def close(self) -> None:
        """
        Close the response and release the connection.

        Automatically called if the response body is read to completion.
        """
        await _close_stream(self._iterator, self.response)

    async def aclose(self) -> None:
        """Close the response and release the connection. Alias for `close()`."""
        await self.close()


def _close_errors() -> tuple[type[Exception], ...]:
    # HTTPX2 can forward a socket error directly from transport shutdown.
    return (*request_exceptions(), OSError)


async def _finish_async_stream(close: Callable[[], Awaitable[None]], error: BaseException | None) -> None:
    try:
        await close()
    except _close_errors():
        if error is None:
            raise


async def _close_raw_stream(stream: AsyncStream[Any]) -> None:
    if isinstance(stream, AsyncStream):
        await stream.close()
    else:
        # Some adapters expose only an async iterator and its HTTP response.
        await stream.response.aclose()


async def _close_stream(iterator: AsyncIterator[object], response: httpx2.Response) -> None:
    # Release the connection before a body iterator's finalizer can suspend.
    try:
        await response.aclose()
    except Exception:
        # HTTPX2 may retry a failed close while finalizing the byte iterator.
        # Preserve the first failure. Do not restart a cancelled close.
        with suppress(*_close_errors()):
            await _close_paused(iterator)
        raise
    await _close_paused(iterator)


async def _close_paused(iterator: AsyncIterator[object]) -> None:
    # A concurrent reader or subclass may already be running this generator.
    if inspect.isasyncgen(iterator) and not iterator.ag_running:
        await iterator.aclose()


class ServerSentEvent:
    def __init__(
        self,
        *,
        event: str | None = None,
        data: str | None = None,
        id: str | None = None,
        retry: int | None = None,
    ) -> None:
        if data is None:
            data = ""

        self._id = id
        self._data = data
        self._event = event or None
        self._retry = retry

    @property
    def event(self) -> str | None:
        return self._event

    @property
    def id(self) -> str | None:
        return self._id

    @property
    def retry(self) -> int | None:
        return self._retry

    @property
    def data(self) -> str:
        return self._data

    def json(self) -> Any:
        return json.loads(self.data)

    @override
    def __repr__(self) -> str:
        return f"ServerSentEvent(event={self.event}, data={self.data}, id={self.id}, retry={self.retry})"


class _SSELineDecoder:
    """Incrementally split CR, LF, and CRLF without copying growing prefixes."""

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._skip_lf = False

    def _append(self, chunk: bytes, start: int, end: int) -> None:
        self._buffer.extend(memoryview(chunk)[start:end])

    def feed(self, chunk: bytes) -> Iterator[bytearray]:
        start = 0
        if type(chunk) is not bytes and type(chunk) is not bytearray:
            chunk = memoryview(chunk).tobytes()
        # Bound each LF search by the next CR so neither scan revisits bytes.
        cr = chunk.find(b"\r")
        while start < len(chunk):
            end = chunk.find(b"\n", start, cr if cr >= 0 else len(chunk))
            if end < 0:
                if cr < 0:
                    break
                end = cr
                cr = chunk.find(b"\r", end + 1)

            if self._skip_lf and end == start and chunk[end] == 10:
                self._skip_lf = False
                start = end + 1
                continue
            self._skip_lf = False
            self._append(chunk, start, end)
            line = self._buffer
            self._buffer = bytearray()
            self._skip_lf = chunk[end] == 13
            start = end + 1
            yield line
        if start < len(chunk):
            self._skip_lf = False
            self._append(chunk, start, len(chunk))

    def finish(self) -> Iterator[bytearray]:
        if self._buffer:
            line = self._buffer
            self._buffer = bytearray()
            yield line


class SSEDecoder:
    """Decode SSE incrementally without imposing a line or event size limit."""

    _data: list[str]
    _event: str | None
    _retry: int | None
    _last_event_id: str | None

    def __init__(self) -> None:
        self._reset()

    def _reset(self) -> None:
        self._event = None
        self._data = []
        self._last_event_id = None
        self._retry = None

    def _decode_lines(self, lines: Iterator[bytearray]) -> Iterator[ServerSentEvent]:
        for line in lines:
            if (
                len(line) >= 64 * 1024
                and line.startswith(b"data:")
                and type(self) is SSEDecoder
                and "decode" not in vars(self)
                and SSEDecoder.decode is _DEFAULT_DECODE
            ):
                # Strip the SSE prefix before decoding. A single emoji can make
                # slicing the decoded value cost four bytes per base64 character.
                start = 6 if line.startswith(b"data: ") else 5
                try:
                    self._data.append(str(memoryview(line)[start:], "utf-8"))
                except UnicodeDecodeError:
                    pass  # Decode the full line below to preserve error offsets.
                else:
                    continue
            sse = self.decode(line.decode())
            if sse:
                yield sse
                del sse

    def iter_bytes(self, iterator: Iterator[bytes]) -> Iterator[ServerSentEvent]:
        """Given raw binary data, yield every event encountered."""
        decoder = _SSELineDecoder()
        try:
            for chunk in iterator:
                yield from self._decode_lines(decoder.feed(chunk))
            yield from self._decode_lines(decoder.finish())
        finally:
            self._reset()

    async def aiter_bytes(self, iterator: AsyncIterator[bytes]) -> AsyncIterator[ServerSentEvent]:
        """Given async raw binary data, yield every event encountered."""
        decoder = _SSELineDecoder()
        try:
            async for chunk in iterator:
                for sse in self._decode_lines(decoder.feed(chunk)):
                    yield sse
                    del sse
            for sse in self._decode_lines(decoder.finish()):
                yield sse
        finally:
            self._reset()

    def decode(self, line: str) -> ServerSentEvent | None:
        # See: https://html.spec.whatwg.org/multipage/server-sent-events.html#event-stream-interpretation  # noqa: E501

        if not line:
            if not self._event and not self._data and not self._last_event_id and self._retry is None:
                return None

            sse = ServerSentEvent(
                event=self._event,
                data="\n".join(self._data),
                id=self._last_event_id,
                retry=self._retry,
            )

            # NOTE: as per the SSE spec, do not reset last_event_id.
            self._event = None
            self._data = []
            self._retry = None

            return sse

        if line.startswith(":"):
            return None

        fieldname, _, value = line.partition(":")

        if value.startswith(" "):
            value = value[1:]

        if fieldname == "event":
            self._event = value
        elif fieldname == "data":
            self._data.append(value)
        elif fieldname == "id":
            if "\0" in value:
                pass
            else:
                self._last_event_id = value
        elif fieldname == "retry":
            try:
                self._retry = int(value)
            except (TypeError, ValueError):
                pass
        else:
            pass  # Field is ignored.

        return None


_DEFAULT_DECODE = SSEDecoder.decode


@runtime_checkable
class SSEBytesDecoder(Protocol):
    def iter_bytes(self, iterator: Iterator[bytes]) -> Iterator[ServerSentEvent]:
        """Given an iterator that yields raw binary data, iterate over it & yield every event encountered"""
        ...

    def aiter_bytes(self, iterator: AsyncIterator[bytes]) -> AsyncIterator[ServerSentEvent]:
        """Given an async iterator that yields raw binary data, iterate over it & yield every event encountered"""
        ...


def is_stream_class_type(typ: type) -> TypeGuard[type[Stream[object]] | type[AsyncStream[object]]]:
    """TypeGuard for determining whether or not the given type is a subclass of `Stream` / `AsyncStream`"""
    origin = get_origin(typ) or typ
    return inspect.isclass(origin) and issubclass(origin, (Stream, AsyncStream))


def extract_stream_chunk_type(
    stream_cls: type,
    *,
    failure_message: str | None = None,
) -> type:
    """Given a type like `Stream[T]`, returns the generic type variable `T`.

    This also handles the case where a concrete subclass is given, e.g.
    ```py
    class MyStream(Stream[bytes]):
        ...

    extract_stream_chunk_type(MyStream) -> bytes
    ```
    """
    from ._base_client import Stream, AsyncStream

    return extract_type_var_from_base(
        stream_cls,
        index=0,
        generic_bases=cast("tuple[type, ...]", (Stream, AsyncStream)),
        failure_message=failure_message,
    )
