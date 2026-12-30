from __future__ import annotations

import sys
import json
import math
import time
import uuid
import email
import asyncio
import inspect
import logging
import platform
import warnings
import email.utils
import concurrent.futures
from io import BytesIO
from types import TracebackType
from random import random
from typing import (
    TYPE_CHECKING,
    Any,
    Dict,
    Type,
    Union,
    Generic,
    Mapping,
    TypeVar,
    Callable,
    Iterable,
    Iterator,
    NoReturn,
    Optional,
    Generator,
    AsyncIterator,
    AsyncGenerator,
    cast,
    overload,
)
from contextlib import aclosing, suppress, contextmanager, asynccontextmanager
from typing_extensions import Unpack, Literal, override, get_origin

import anyio
import httpx2
import pydantic
from httpx2 import URL
from pydantic import PrivateAttr

from . import _retry, _exceptions
from ._qs import Querystring
from ._files import to_httpx_files, async_to_httpx_files
from ._types import (
    Body,
    Omit,
    Query,
    Headers,
    Timeout,
    NotGiven,
    ResponseT,
    AnyMapping,
    PostParser,
    BinaryTypes,
    RequestFiles,
    HttpxSendArgs,
    RequestOptions,
    AsyncBinaryTypes,
    HttpxRequestFiles,
    ModelBuilderProtocol,
    omit,
    not_given,
)
from ._utils import SensitiveHeadersFilter, is_dict, is_list, asyncify, is_given, lru_cache, is_mapping
from ._compat import PYDANTIC_V1, model_copy
from ._httpx2 import (
    status_exceptions,
    uses_default_send,
    request_exceptions,
    timeout_exceptions,
    http_response_types,
    normalize_httpx_url,
    is_httpx2_sync_client,
    normalize_httpx2_auth,
    is_httpx2_async_client,
    normalize_httpx_timeout,
    normalize_httpx2_timeout,
    is_legacy_httpx_sync_client,
    normalize_legacy_httpx_auth,
    is_legacy_httpx_async_client,
    normalize_legacy_httpx_timeout,
)
from ._models import GenericModel, SecurityOptions, FinalRequestOptions, validate_type, construct_type
from ._response import (
    APIResponse,
    BaseAPIResponse,
    AsyncAPIResponse,
    extract_response_type,
)
from ._constants import (
    DEFAULT_TIMEOUT,
    MAX_RETRY_DELAY,
    DEFAULT_MAX_RETRIES,
    INITIAL_RETRY_DELAY,
    RAW_RESPONSE_HEADER,
    MAX_RETRY_AFTER_DELAY,
    OVERRIDE_CAST_TO_HEADER,
    DEFAULT_CONNECTION_LIMITS,
)
from ._streaming import Stream, SSEDecoder, AsyncStream, SSEBytesDecoder
from ._exceptions import (
    OpenAIError,
    APIStatusError,
    APITimeoutError,
    APIConnectionError,
    APIResponseValidationError,
)
from ._utils._json import openapi_dumps
from ._utils._logs import get_http_method_for_logging
from ._legacy_response import LegacyAPIResponse
from ._vendor.httpx_aiohttp import Httpx2AiohttpClient

log: logging.Logger = logging.getLogger(__name__)
log.addFilter(SensitiveHeadersFilter())


class _SendRequestArgs(HttpxSendArgs, total=False):
    # Only the SDK dispatch layer consumes this argument.
    observation: _retry.Observation


class _ReadErrorWithRetryAfter(Exception):
    """Pass only retry headers from a failed buffered read to the retry scheduler."""

    def __init__(self, error: Exception, headers: httpx2.Headers) -> None:
        super().__init__("Incomplete response body")
        self.error = error
        self.retry_headers = httpx2.Headers(
            [(key, value) for key, value in headers.raw if key.lower() in (b"retry-after", b"retry-after-ms")]
        )


def _invalid_configuration_strict(data: object, cast_to: type) -> bool:
    # Check the final wire values before Pydantic can coerce 1 or "true" into a boolean.
    if not is_dict(data) or (
        "output" not in data and data.get("type") not in ("response.output_item.done", "response.completed")
    ):
        return False

    from .types.responses import Response, ResponseStreamEvent

    if cast_to is Response:
        output = data.get("output")
    elif cast_to is ResponseStreamEvent and data.get("type") == "response.output_item.done":
        output = [data.get("item")]
    elif (
        cast_to is ResponseStreamEvent
        and data.get("type") == "response.completed"
        and is_dict(body := data.get("response"))
    ):
        output = body.get("output")
    else:
        return False

    if not is_list(output):
        return False
    for item in output:
        if not is_dict(item) or item.get("type") != "configuration_update":
            continue
        text = item.get("text")
        if not is_dict(text) or not is_dict(fmt := text.get("format")) or fmt.get("type") != "json_schema":
            continue
        strict = fmt.get("strict")
        if strict is not None and not isinstance(strict, bool):
            return True
    return False


def _wants_raw_response(options: FinalRequestOptions) -> bool:
    # Both with_raw_response and with_streaming_response set this header.
    return is_given(options.headers) and bool(options.headers.get(RAW_RESPONSE_HEADER))


def _finish_success(observation: _retry.Observation | None, result: object) -> _retry.CallFinishedEvent | None:
    if observation is None:
        return None

    summary = observation.finish("success")
    if isinstance(result, (LegacyAPIResponse, BaseAPIResponse)):
        result.call_summary = summary
    return summary


@contextmanager
def _close_on_retry_error(response: httpx2.Response) -> Generator[None, None, None]:
    """A failed retry decision leaves no caller to close a streamed rejection."""
    try:
        yield
    except BaseException:
        with suppress(Exception):
            response.close()
        raise


@asynccontextmanager
async def _aclose_on_retry_error(response: httpx2.Response) -> AsyncGenerator[None, None]:
    try:
        yield
    except BaseException:
        with anyio.CancelScope(shield=True), suppress(Exception):
            await response.aclose()
        raise


class _RequestBodyReplay:
    def __init__(self, options: FinalRequestOptions | None = None, *, is_async: bool = False) -> None:
        self._positions: list[tuple[object, int]] = []
        self._rewound: bool | None = None
        self._replayable = options is None or (
            self._capture(options.content, async_content=is_async)
            and all(self._capture(content) for content in _iter_file_contents(options.files))
        )

    @classmethod
    def from_request(
        cls, request: httpx2.Request, *, is_async: bool = False, allow_sequences: bool = False
    ) -> _RequestBodyReplay:
        """A credential refresh resends the prepared HTTPX request."""
        replay = cls()
        if isinstance(getattr(request, "_content", None), bytes):
            return replay

        stream = request.stream
        fields = getattr(stream, "fields", None)
        if isinstance(fields, list):
            files = (getattr(field, "file", None) for field in cast(list[object], fields))
            replay._replayable = all(isinstance(file, str) or replay._capture(file) for file in files)
        else:
            source = getattr(stream, "_stream", None)
            # Only subject-token clients already replay concrete binary sequences.
            if allow_sequences and type(source) in (list, tuple):
                return replay
            # Rewinding a file cannot restart a consumed iterator. HTTPX must
            # use the reader corresponding to this transport on every send.
            reader = getattr(source, "aread" if is_async else "read", None)
            replay._replayable = callable(reader) and replay._capture_position(source)
        return replay

    def _capture(self, content: object, *, async_content: bool = False) -> bool:
        if content is None or isinstance(content, (bytes, bytearray)):
            return True

        if not callable(getattr(content, "read", None)):
            # Iterable protocols do not guarantee a fresh iterator: a wrapper can
            # return the same stored generator. Only trust known concrete containers.
            return type(content) in (list, tuple)

        # HTTPX uses aread for async raw content, but read for multipart files.
        # A sync read method alone cannot restart an exhausted async iterator.
        if async_content and not callable(getattr(content, "aread", None)):
            return False

        return self._capture_position(content)

    def _capture_position(self, content: object) -> bool:
        seekable = getattr(content, "seekable", None)
        tell = getattr(content, "tell", None)
        seek = getattr(content, "seek", None)
        if not callable(seekable) or not callable(tell) or not callable(seek):
            return False
        if any(inspect.iscoroutinefunction(method) for method in (seekable, tell, seek)):
            return False
        try:
            if not seekable():
                return False
            position = tell()
        except (OSError, ValueError):
            return False
        if not isinstance(position, int):
            return False
        self._positions.append((content, position))
        return True

    def rewind_for_retry(self) -> bool:
        # The SDK creates a new replay object for each attempt. Preparing
        # a streamed retry and scheduling it must share a single rewind.
        if self._rewound is None:
            self._rewound = self.rewind()
        return self._rewound

    def rewind(self) -> bool:
        # Reject a non-replayable body before moving any of its streams.
        if not self._replayable:
            return False
        for content, position in self._positions:
            seek = getattr(content, "seek", None)
            tell = getattr(content, "tell", None)
            if not callable(seek) or not callable(tell):
                return False
            try:
                seek(position)
                if tell() != position:
                    return False
            except (OSError, ValueError):
                return False
        return True


def _iter_file_contents(files: HttpxRequestFiles | None) -> Iterator[object]:
    if files is None:
        return

    entries = files.items() if isinstance(files, Mapping) else files
    for _, file in entries:
        if isinstance(file, tuple) and len(file) > 1:
            yield file[1]
        else:
            yield file


class _CaptureExpired(Exception):
    pass


@contextmanager
def _capture_for_retry(response: httpx2.Response) -> Generator[Callable[[bytes], None], None, None]:
    allowance = _retry.saved_error_bytes.get()
    # HTTPX2 bounds output from compressed chunks before yielding them.
    # A legacy HTTPX decoder can inflate an entire chunk at once.
    if allowance == 0 or not isinstance(response, httpx2.Response):
        raise _CaptureExpired
    limit = 4 << 20 if allowance is None else allowance
    with BytesIO() as body:

        def append(chunk: bytes) -> None:
            # Count decoded bytes. A compressed body can exceed Content-Length.
            if body.tell() + len(chunk) > limit:
                raise _CaptureExpired
            body.write(chunk)

        yield append
        # Match HTTPX2 read()/aread(): expose the body only when it is complete.
        response._content = body.getvalue()


def _read_for_retry(response: httpx2.Response, timeout: float) -> None:
    # HTTP/1 applies the request's read timeout between chunks. Also check
    # elapsed time so a trickling body cannot consume the whole retry budget.
    if response.http_version not in ("HTTP/1.1", "HTTP/1.0") or not isinstance(response.stream, httpx2.SyncByteStream):
        # Do not change the timeout of a multiplexed connection.
        response.close()
        return
    request = response.request
    timeouts = request.extensions.get("timeout", {})
    stream = response.stream
    deadline = time.monotonic() + timeout

    class RetryStream(httpx2.SyncByteStream):
        @override
        def __iter__(self) -> Iterator[bytes]:
            for i, chunk in enumerate(stream):
                if i and time.monotonic() >= deadline:
                    raise _CaptureExpired
                yield chunk

        @override
        def close(self) -> None:
            stream.close()

    read_timeout = timeouts.get("read")
    request.extensions["timeout"] = {
        **timeouts,
        "read": timeout if read_timeout is None else min(timeout, read_timeout),
    }
    response.stream = RetryStream()
    try:
        with _capture_for_retry(response) as append:
            for chunk in response.iter_bytes():
                append(chunk)
    except _CaptureExpired:
        response.close()
    except httpx2.ReadTimeout:
        if (
            "network_stream" not in response.extensions
            or (read_timeout is not None and read_timeout <= timeout)
            or time.monotonic() < deadline
        ):
            raise
        response.close()
    finally:
        response.stream = stream
        request.extensions["timeout"] = timeouts


# TODO: make base page type vars covariant
SyncPageT = TypeVar("SyncPageT", bound="BaseSyncPage[Any]")
AsyncPageT = TypeVar("AsyncPageT", bound="BaseAsyncPage[Any]")


_T = TypeVar("_T")
_T_co = TypeVar("_T_co", covariant=True)

_StreamT = TypeVar("_StreamT", bound=Stream[Any])
_AsyncStreamT = TypeVar("_AsyncStreamT", bound=AsyncStream[Any])

if TYPE_CHECKING:
    from httpx2._config import (
        DEFAULT_TIMEOUT_CONFIG,
    )

    HTTPX_DEFAULT_TIMEOUT = DEFAULT_TIMEOUT_CONFIG
else:
    try:
        from httpx2._config import DEFAULT_TIMEOUT_CONFIG as HTTPX_DEFAULT_TIMEOUT
    except ImportError:
        # taken from https://github.com/encode/httpx/blob/3ba5fe0d7ac70222590e759c31442b1cab263791/httpx/_config.py#L366
        HTTPX_DEFAULT_TIMEOUT = Timeout(5.0)


class PageInfo:
    """Stores the necessary information to build the request to retrieve the next page.

    Either `url` or `params` must be set.
    """

    url: URL | NotGiven
    params: Query | NotGiven
    json: Body | NotGiven

    @overload
    def __init__(
        self,
        *,
        url: URL,
    ) -> None: ...

    @overload
    def __init__(
        self,
        *,
        params: Query,
    ) -> None: ...

    @overload
    def __init__(
        self,
        *,
        json: Body,
    ) -> None: ...

    def __init__(
        self,
        *,
        url: URL | NotGiven = not_given,
        json: Body | NotGiven = not_given,
        params: Query | NotGiven = not_given,
    ) -> None:
        self.url = url
        self.json = json
        self.params = params

    @override
    def __repr__(self) -> str:
        if self.url:
            return f"{self.__class__.__name__}(url={self.url})"
        if self.json:
            return f"{self.__class__.__name__}(json={self.json})"
        return f"{self.__class__.__name__}(params={self.params})"


class BasePage(GenericModel, Generic[_T]):
    """
    Defines the core interface for pagination.

    Type Args:
        ModelT: The pydantic model that represents an item in the response.

    Methods:
        has_next_page(): Check if there is another page available
        next_page_info(): Get the necessary information to make a request for the next page
    """

    _options: FinalRequestOptions = PrivateAttr()
    _model: Type[_T] = PrivateAttr()

    def has_next_page(self) -> bool:
        items = self._get_page_items()
        # Preserve support for custom pages returning non-list iterables.
        if not items:  # ty: ignore[truthiness-test-of-iterable]
            return False
        return self.next_page_info() is not None

    def next_page_info(self) -> Optional[PageInfo]: ...

    # Concrete page subclasses supply the items; preserve the existing base-class behavior.
    def _get_page_items(self) -> Iterable[_T]:  # ty: ignore[invalid-implicit-return-in-function-with-stub-body]
        ...

    def _params_from_url(self, url: URL) -> httpx2.QueryParams:
        # TODO: do we have to preprocess params here?
        return httpx2.QueryParams(cast(Any, self._options.params)).merge(url.params)

    def _info_to_options(self, info: PageInfo) -> FinalRequestOptions:
        options = model_copy(self._options)
        options._strip_raw_response_header()

        if not isinstance(info.params, NotGiven):
            options.params = {**options.params, **info.params}
            return options

        if not isinstance(info.url, NotGiven):
            params = self._params_from_url(info.url)
            url = info.url.copy_with(params=params)
            options.params = dict(url.params)
            options.url = str(url)
            return options

        if not isinstance(info.json, NotGiven):
            if not is_mapping(info.json):
                raise TypeError("Pagination is only supported with mappings")

            if not options.json_data:
                options.json_data = {**info.json}
            else:
                if not is_mapping(options.json_data):
                    raise TypeError("Pagination is only supported with mappings")

                options.json_data = {**options.json_data, **info.json}
            return options

        raise ValueError("Unexpected PageInfo state")


class BaseSyncPage(BasePage[_T], Generic[_T]):
    _client: SyncAPIClient = pydantic.PrivateAttr()

    def _set_private_attributes(
        self,
        client: SyncAPIClient,
        model: Type[_T],
        options: FinalRequestOptions,
    ) -> None:
        if (not PYDANTIC_V1) and getattr(self, "__pydantic_private__", None) is None:
            self.__pydantic_private__ = {}

        self._model = model
        self._client = client
        self._options = options

    # Pydantic uses a custom `__iter__` method to support casting BaseModels
    # to dictionaries. e.g. dict(model).
    # As we want to support `for item in page`, this is inherently incompatible
    # with the default pydantic behaviour. It is not possible to support both
    # use cases at once. Fortunately, this is not a big deal as all other pydantic
    # methods should continue to work as expected as there is an alternative method
    # to cast a model to a dictionary, model.dict(), which is used internally
    # by pydantic.
    def __iter__(self) -> Iterator[_T]:  # ty: ignore[incompatible-method-override]
        for page in self.iter_pages():
            for item in page._get_page_items():
                yield item

    def iter_pages(self: SyncPageT) -> Iterator[SyncPageT]:
        page = self
        while True:
            yield page
            if page.has_next_page():
                page = page.get_next_page()
            else:
                return

    def get_next_page(self: SyncPageT) -> SyncPageT:
        info = self.next_page_info()
        if not info:
            raise RuntimeError(
                "No next page expected; please check `.has_next_page()` before calling `.get_next_page()`."
            )

        options = self._info_to_options(info)
        return self._client._request_api_list(self._model, page=self.__class__, options=options)


class AsyncPaginator(Generic[_T, AsyncPageT]):
    def __init__(
        self,
        client: AsyncAPIClient,
        options: FinalRequestOptions,
        page_cls: Type[AsyncPageT],
        model: Type[_T],
    ) -> None:
        self._model = model
        self._client = client
        self._options = options
        self._page_cls = page_cls

    def __await__(self) -> Generator[Any, None, AsyncPageT]:
        return self._get_page().__await__()

    async def _get_page(self) -> AsyncPageT:
        def _parser(resp: AsyncPageT) -> AsyncPageT:
            resp._set_private_attributes(
                model=self._model,
                options=self._options,
                client=self._client,
            )
            return resp

        self._options.post_parser = _parser

        return await self._client.request(self._page_cls, self._options)

    async def __aiter__(self) -> AsyncIterator[_T]:
        async for item in await self:
            yield item


class BaseAsyncPage(BasePage[_T], Generic[_T]):
    _client: AsyncAPIClient = pydantic.PrivateAttr()

    def _set_private_attributes(
        self,
        model: Type[_T],
        client: AsyncAPIClient,
        options: FinalRequestOptions,
    ) -> None:
        if (not PYDANTIC_V1) and getattr(self, "__pydantic_private__", None) is None:
            self.__pydantic_private__ = {}

        self._model = model
        self._client = client
        self._options = options

    async def __aiter__(self) -> AsyncIterator[_T]:
        async for page in self.iter_pages():
            for item in page._get_page_items():
                yield item

    async def iter_pages(self: AsyncPageT) -> AsyncIterator[AsyncPageT]:
        page = self
        while True:
            yield page
            if page.has_next_page():
                page = await page.get_next_page()
            else:
                return

    async def get_next_page(self: AsyncPageT) -> AsyncPageT:
        info = self.next_page_info()
        if not info:
            raise RuntimeError(
                "No next page expected; please check `.has_next_page()` before calling `.get_next_page()`."
            )

        options = self._info_to_options(info)
        return await self._client._request_api_list(self._model, page=self.__class__, options=options)


_HttpxClientT = TypeVar("_HttpxClientT", bound=Union[httpx2.Client, httpx2.AsyncClient])
_DefaultStreamT = TypeVar("_DefaultStreamT", bound=Union[Stream[Any], AsyncStream[Any]])


class BaseClient(Generic[_HttpxClientT, _DefaultStreamT]):
    _client: _HttpxClientT
    _version: str
    _configured_base_url: URL
    max_retries: int
    timeout: Union[float, Timeout, None]
    _strict_response_validation: bool
    _idempotency_header: str | None
    _default_stream_cls: type[_DefaultStreamT] | None = None

    def __init__(
        self,
        *,
        version: str,
        base_url: str | URL,
        _strict_response_validation: bool,
        max_retries: int = DEFAULT_MAX_RETRIES,
        timeout: float | Timeout | None = DEFAULT_TIMEOUT,
        custom_headers: Mapping[str, str] | None = None,
        custom_query: Mapping[str, object] | None = None,
    ) -> None:
        self._version = version
        self._configured_base_url = self._enforce_trailing_slash(normalize_httpx_url(base_url))
        self.max_retries = max_retries
        self.timeout = timeout
        self._custom_headers = custom_headers or {}
        self._custom_query = custom_query or {}
        self._strict_response_validation = _strict_response_validation
        self._idempotency_header = None
        self._platform: Platform | None = None

        self._validate_max_retries(max_retries)

    def _enforce_trailing_slash(self, url: URL) -> URL:
        path, separator, query = url.raw_path.partition(b"?")
        if path.endswith(b"/"):
            return url
        return url.copy_with(raw_path=path + b"/" + separator + query)

    def _make_status_error_from_response(
        self,
        response: httpx2.Response,
    ) -> APIStatusError:
        err_msg, body = self._parse_status_error_response(response)
        return self._make_status_error(err_msg, body=body, response=response)

    @staticmethod
    def _parse_status_error_response(response: httpx2.Response) -> tuple[str, object]:
        err_msg = f"Error code: {response.status_code}"
        if response.is_closed and not response.is_stream_consumed:
            # We can't read the response body as it has been closed
            # before it was read. This can happen if an event hook
            # raises a status error.
            body = None
        else:
            try:
                err_text = response.text.strip()
            except httpx2.ResponseNotRead:
                if response.status_code == 429 and response.is_closed:
                    # The optional read stopped before we had a complete body.
                    return err_msg, None
                raise
            body = err_text

            try:
                body = json.loads(err_text)
            except Exception:
                pass
            else:
                # Keep full response details available through the error attributes,
                # but only include the designated message field in exception text.
                error = body.get("error", body) if is_mapping(body) else None
                message = error.get("message") if is_mapping(error) else None
                if isinstance(message, str) and message:
                    err_msg += f" - {message}"

        return err_msg, body

    def _make_status_error(
        self,
        err_msg: str,
        *,
        body: object,
        response: httpx2.Response,
    ) -> _exceptions.APIStatusError:
        raise NotImplementedError()

    def _auth_headers(
        self,
        security: SecurityOptions,  # noqa: ARG002
    ) -> dict[str, str]:
        return {}

    def _auth_query(
        self,
        security: SecurityOptions,  # noqa: ARG002
    ) -> dict[str, str]:
        return {}

    def _custom_auth(
        self,
        security: SecurityOptions,  # noqa: ARG002
    ) -> httpx2.Auth | None:
        return None

    def _build_headers(self, options: FinalRequestOptions, *, retries_taken: int = 0) -> httpx2.Headers:
        custom_headers = options.headers or {}
        headers_dict = _merge_headers(self._auth_headers(options.security), self.default_headers, custom_headers)
        self._validate_headers(headers_dict, custom_headers)

        # headers are case-insensitive while dictionaries are not.
        headers = httpx2.Headers(headers_dict)

        idempotency_header = self._idempotency_header
        if idempotency_header and options.idempotency_key and idempotency_header not in headers:
            headers[idempotency_header] = options.idempotency_key

        # Don't set these headers if they were already set or removed by the caller. We check
        # `custom_headers`, which can contain `Omit()`, instead of `headers` to account for the removal case.
        lower_custom_headers = [header.lower() for header in custom_headers]
        if "x-stainless-retry-count" not in lower_custom_headers:
            headers["x-stainless-retry-count"] = str(retries_taken)
        if "x-stainless-read-timeout" not in lower_custom_headers:
            timeout = normalize_httpx_timeout(
                self.timeout if isinstance(options.timeout, NotGiven) else options.timeout
            )
            if isinstance(timeout, Timeout):
                timeout = timeout.read
            if timeout is not None:
                headers["x-stainless-read-timeout"] = str(timeout)

        return headers

    def _prepare_url(self, url: str) -> URL:
        """
        Merge a URL argument together with any 'base_url' on the client,
        to create the URL used for the outgoing request.
        """
        # Copied from httpx's `_merge_url` method.
        merge_url = URL(url)
        if merge_url.is_relative_url:
            merge_raw_path = self.base_url.raw_path + merge_url.raw_path.lstrip(b"/")
            return self.base_url.copy_with(raw_path=merge_raw_path)

        return merge_url

    def _websocket_query_params(self, url: URL, extra_query: Query) -> httpx2.QueryParams:
        # Retire logical defaults before encoding so replacing a nested value
        # cannot leave behind fields from the old value.
        overridden = dict.fromkeys(extra_query, omit)
        defaults = _merge_mappings(self.default_query, overridden)
        params = httpx2.QueryParams(self.qs.stringify(cast(Any, defaults))).merge(url.params)
        params = httpx2.QueryParams([(key, value) for key, value in params.multi_items() if key not in overridden])
        if isinstance(extra_query, httpx2.QueryParams):
            return params.merge(extra_query)
        # WebSocket per-call None and sequences historically used httpx's
        # blank values and repeated keys, while defaults use the REST encoder.
        values = _merge_mappings({}, extra_query)
        for key, value in values.items():
            if value is None:
                values[key] = ""
            elif isinstance(value, (list, tuple)):
                values[key] = ["" if item is None else item for item in cast(Iterable[object], value)]
        return params.merge(self.qs.stringify(cast(Any, values), array_format="repeat"))

    def _make_sse_decoder(self) -> SSEDecoder | SSEBytesDecoder:
        return SSEDecoder()

    def _build_request(
        self,
        options: FinalRequestOptions,
        *,
        retries_taken: int = 0,
    ) -> httpx2.Request:
        # Request bodies, files, URLs, and custom options can contain private data.
        log.debug(
            "Building HTTP request: method=%s retries_taken=%i",
            get_http_method_for_logging(options.method),
            retries_taken,
        )
        kwargs: dict[str, Any] = {}

        json_data = options.json_data
        if options.extra_json is not None:
            if json_data is None:
                json_data = cast(Body, options.extra_json)
            elif is_mapping(json_data):
                json_data = _merge_mappings(json_data, options.extra_json)
            else:
                raise RuntimeError(f"Unexpected JSON data type, {type(json_data)}, cannot merge with `extra_body`")

        headers = self._build_headers(options, retries_taken=retries_taken)
        params = _merge_mappings({**self._auth_query(options.security), **self.default_query}, options.params)
        content_type = headers.get("Content-Type")
        files = options.files

        # If the given Content-Type header is multipart/form-data then it
        # has to be removed so that httpx can generate the header with
        # additional information for us as it has to be in this form
        # for the server to be able to correctly parse the request:
        # multipart/form-data; boundary=---abc--
        if content_type is not None and content_type.startswith("multipart/form-data"):
            if "boundary" not in content_type:
                # only remove the header if the boundary hasn't been explicitly set
                # as the caller doesn't want httpx to come up with their own boundary
                headers.pop("Content-Type")

            # As we are now sending multipart/form-data instead of application/json
            # we need to tell httpx to use it, https://www.python-httpx.org/advanced/clients/#multipart-file-encoding
            if json_data:
                if not is_dict(json_data):
                    raise TypeError(
                        f"Expected query input to be a dictionary for multipart requests but got {type(json_data)} instead."
                    )
                kwargs["data"] = self._serialize_multipartform(json_data)

            # httpx determines whether or not to send a "multipart/form-data"
            # request based on the truthiness of the "files" argument.
            # This gets around that issue by generating a dict value that
            # evaluates to true.

            # https://github.com/encode/httpx/discussions/2399#discussioncomment-3814186
            if not files:
                files = cast(HttpxRequestFiles, ForceMultipartDict())

        # Keep gateway options out of the path and the single-value params
        # dictionary below. Leave provider-specific URL builders alone.
        gateway = None
        if (
            b"?" in self.base_url.raw_path
            and type(self)._prepare_url is BaseClient._prepare_url
            and getattr(self, "_provider", None) is None
            and (endpoint := URL(options.url)).is_relative_url
            and not endpoint.host
        ):
            gateway = self._enforce_trailing_slash(self.base_url)
            # HTTP client defaults can replace an endpoint query entirely.
            # Check the original names as well as the final encoded keys.
            keys = set(gateway.params)
            if not keys.isdisjoint(endpoint.params) or not keys.isdisjoint(params):
                raise ValueError("Set each query parameter in either base_url or the request, never both.")
            path = gateway.raw_path.partition(b"?")[0] + endpoint.raw_path.lstrip(b"/")
            prepared_url = gateway.copy_with(raw_path=path)
        else:
            prepared_url = self._prepare_url(options.url)
        # preserve hard-coded query params from the url
        if params and prepared_url.query:
            params = {**dict(prepared_url.params.items()), **params}
            prepared_url = prepared_url.copy_with(raw_path=prepared_url.raw_path.split(b"?", 1)[0])

        is_body_allowed = options.method.lower() != "get"

        if is_body_allowed:
            if options.content is not None and json_data is not None:
                raise TypeError("Passing both `content` and `json_data` is not supported")
            if options.content is not None and files is not None:
                raise TypeError("Passing both `content` and `files` is not supported")
            if options.content is not None:
                kwargs["content"] = options.content
            elif isinstance(json_data, bytes):
                kwargs["content"] = json_data
            elif not files:
                # Don't set content when JSON is sent as multipart/form-data,
                # since httpx's content param overrides other body arguments
                kwargs["content"] = openapi_dumps(json_data) if is_given(json_data) and json_data is not None else None
            kwargs["files"] = files
        else:
            headers.pop("Content-Type", None)
            kwargs.pop("data", None)

        timeout = self.timeout if isinstance(options.timeout, NotGiven) else options.timeout
        request_url = str(prepared_url)
        request_headers = list(headers.multi_items())
        if is_legacy_httpx_sync_client(self._client) or is_legacy_httpx_async_client(self._client):
            timeout = normalize_legacy_httpx_timeout(timeout)
        else:
            timeout = normalize_httpx2_timeout(timeout)

        # TODO: report this error to httpx
        request = self._client.build_request(
            headers=request_headers,
            timeout=timeout,
            method=options.method,
            url=request_url,
            # the `Query` type that we use is incompatible with qs'
            # `Params` type as it needs to be typed as `Mapping[str, object]`
            # so that passing a `TypedDict` doesn't cause an error.
            # https://github.com/microsoft/pyright/issues/3526#event-6715453066
            params=self.qs.stringify(cast(Mapping[str, Any], params)) if params else None,
            **kwargs,
        )
        if gateway is not None and gateway.query:
            actual = request.url
            if (actual.scheme, actual.host, actual.port) != (gateway.scheme, gateway.host, gateway.port):
                raise ValueError("The HTTP client changed the base_url destination.")
            if actual.raw_path.partition(b"?")[0] != prepared_url.raw_path.partition(b"?")[0]:
                raise ValueError("The HTTP client changed the request path.")
            if not set(gateway.params).isdisjoint(request.url.params):
                raise ValueError("Set each query parameter in either base_url or the request, never both.")
            query = gateway.query + (b"&" + request.url.query if request.url.query else b"")
            request.url = request.url.copy_with(query=query)
        return request

    def _serialize_multipartform(self, data: Mapping[object, object]) -> dict[str, object]:
        items = self.qs.stringify_items(
            # TODO: type ignore is required as stringify_items is well typed but we can't be
            # well typed without heavy validation.
            data,  # ty: ignore[invalid-argument-type]
            array_format="brackets",
        )
        serialized: dict[str, object] = {}
        for key, value in items:
            existing = serialized.get(key)

            if not existing:
                serialized[key] = value
                continue

            # If a value has already been set for this key then that
            # means we're sending data like `array[]=[1, 2, 3]` and we
            # need to tell httpx that we want to send multiple values with
            # the same key which is done by using a list or a tuple.

            # Note: 2d arrays should never result in the same key at both
            # levels so it's safe to assume that if the value is a list,
            # it was because we changed it to be a list.
            if is_list(existing):
                existing.append(value)
            else:
                serialized[key] = [existing, value]

        return serialized

    def _maybe_override_cast_to(self, cast_to: type[ResponseT], options: FinalRequestOptions) -> type[ResponseT]:
        if not is_given(options.headers):
            return cast_to

        # make a copy of the headers so we don't mutate user-input
        headers = dict(options.headers)

        # we internally support defining a temporary header to override the
        # default `cast_to` type for use with `.with_raw_response` and `.with_streaming_response`
        # see _response.py for implementation details
        override_cast_to = headers.pop(OVERRIDE_CAST_TO_HEADER, not_given)
        if is_given(override_cast_to):
            options.headers = headers
            return cast(Type[ResponseT], override_cast_to)

        return cast_to

    def _should_stream_response_body(self, request: httpx2.Request) -> bool:
        return request.headers.get(RAW_RESPONSE_HEADER) == "stream"

    def _process_response_data(
        self,
        *,
        data: object,
        cast_to: type[ResponseT],
        response: httpx2.Response,
    ) -> ResponseT:
        if data is None:
            return cast(ResponseT, None)

        if cast_to is object:
            return cast(ResponseT, data)

        try:
            if inspect.isclass(cast_to) and issubclass(cast_to, ModelBuilderProtocol):
                return cast(ResponseT, cast_to.build(response=response, data=data))

            if _invalid_configuration_strict(data, cast_to):
                raise APIResponseValidationError(
                    response=response,
                    body=data,
                    message="Expected a boolean or null for configuration_update.text.format.strict.",
                )

            if self._strict_response_validation:
                # Temporary compatibility for the file-batch discriminator typo. Keep
                # the published Literal until the next major, but validate real responses.
                # Remove when VectorStoreFileBatch accepts the canonical spelling.
                if is_dict(data) and data.get("object") == "vector_store.file_batch":
                    from .types.vector_stores import VectorStoreFileBatch

                    if cast_to is VectorStoreFileBatch:
                        validated = validate_type(
                            type_=VectorStoreFileBatch, value={**data, "object": "vector_store.files_batch"}
                        )
                        # Restore only this field on the validated instance; do not mutate
                        # the response or skip validation of any other field.
                        object.__setattr__(validated, "object", data["object"])
                        return cast(ResponseT, validated)
                return validate_type(type_=cast_to, value=data)

            if (
                not PYDANTIC_V1
                and type(data) is dict
                and data.get("object") == "chat.completion.chunk"
                and {"id", "model", "created"} <= data.keys()
                and type(choices := data.get("choices")) is list
                and all(type(c) is dict and type(c.get("delta")) is dict for c in choices)
            ):
                from .types.chat import ChatCompletionChunk

                if cast_to is ChatCompletionChunk:
                    # Parse the whole chunk in one pass, without coercing malformed fields.
                    with suppress(pydantic.ValidationError):
                        chunk = ChatCompletionChunk.model_validate(data, strict=True)
                        # Unchecked construction keeps extras on these models but only
                        # marks declared fields as set. Leave control keys to it.
                        for part in (chunk, *chunk.choices, *(c.delta for c in chunk.choices)):
                            if extra := part.model_extra:
                                if any(key.startswith("_") for key in extra):
                                    break
                                part.model_fields_set.difference_update(extra)
                        else:
                            return cast(ResponseT, chunk)

            return cast(ResponseT, construct_type(type_=cast_to, value=data))
        except pydantic.ValidationError as err:
            raise APIResponseValidationError(response=response, body=data) from err

    @property
    def qs(self) -> Querystring:
        return Querystring()

    @property
    def custom_auth(self) -> httpx2.Auth | None:
        return None

    @property
    def auth_headers(self) -> dict[str, str]:
        return {}

    @property
    def default_headers(self) -> dict[str, str | Omit]:
        return {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": self.user_agent,
            **self.platform_headers(),
            **self._custom_headers,
        }

    @property
    def default_query(self) -> dict[str, object]:
        return {
            **self._custom_query,
        }

    def _validate_headers(
        self,
        headers: Headers,  # noqa: ARG002
        custom_headers: Headers,  # noqa: ARG002
    ) -> None:
        """Validate the given default headers and custom headers.

        Does nothing by default.
        """
        return

    @property
    def user_agent(self) -> str:
        return f"{self.__class__.__name__}/Python {self._version}"

    @property
    def _base_url(self) -> URL:
        # Generated WebSocket clients must honor the same module overrides as HTTP.
        return self.base_url

    @property
    def base_url(self) -> URL:
        return self._configured_base_url

    @base_url.setter
    def base_url(self, url: URL | str) -> None:
        self._configured_base_url = self._enforce_trailing_slash(normalize_httpx_url(url))

    def platform_headers(self) -> Dict[str, str]:
        # the actual implementation is in a separate `lru_cache` decorated
        # function because adding `lru_cache` to methods will leak memory
        # https://github.com/python/cpython/issues/88476
        return platform_headers(self._version, platform=self._platform)

    def _parse_retry_after_header(self, response_headers: Optional[httpx2.Headers] = None) -> float | None:
        """Returns a float of the number of seconds (not milliseconds) to wait after retrying, or None if unspecified.

        About the Retry-After header: https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Retry-After
        See also  https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Retry-After#syntax
        """
        return self._retry_hint(response_headers)[0]

    def _retry_hint(
        self,
        response_headers: httpx2.Headers | None,
        *,
        planned_delay: float | None = None,
        planning_started: float | None = None,
    ) -> tuple[float | None, _retry.DelaySource, float | None]:
        if response_headers is None:
            return None, "backoff", None

        # Prefer milliseconds, then seconds (allowing nonstandard floats).
        rejected: tuple[float | None, _retry.DelaySource, float | None] = (None, "backoff", None)
        require_positive = False
        for header, divisor in (("retry-after-ms", 1000), ("retry-after", 1)):
            value = response_headers.get(header)
            if value is None:
                continue
            paired_ms = header == "retry-after-ms" and "retry-after" in response_headers
            # float() accepts Unicode digits, non-HTTP whitespace and underscores.
            nonstandard = (paired_ms or rejected[0] is not None) and (
                "_" in value or not value.isascii() or not value.strip(" \t").isprintable()
            )
            if rejected[0] is not None and nonstandard:
                return rejected
            try:
                delay = float(value)
            except ValueError:
                continue
            if delay == math.inf and value.strip().lower() not in ("inf", "+inf", "infinity", "+infinity"):
                # Numeric overflow is an excessive server delay, not a malformed
                # infinity literal. Keep a finite sentinel so retry eligibility
                # refuses it instead of falling back to a shorter wait.
                return sys.float_info.max, header, None
            if paired_ms:
                # A larger budget must not turn an excessive malformed value
                # into permission to retry before a valid Retry-After.
                if nonstandard and math.isfinite(delay) and delay / divisor > MAX_RETRY_AFTER_DELAY:
                    return sys.float_info.max, header, None
                # A negative value can round to -0.0. Preserve the precedence of literal zero.
                negative_underflow = (
                    delay == 0
                    and value.lstrip(" \t").startswith("-")
                    and any(char in "123456789" for char in value.lower().partition("e")[0])
                )
                # Only a positive fallback may replace a previously selected hint.
                # Never shorten an excessive delay, even if its spelling is nonstandard.
                require_positive = not math.isfinite(delay) or (
                    (nonstandard or negative_underflow) and delay >= 0 and delay / divisor <= MAX_RETRY_AFTER_DELAY
                )
            if header == "retry-after-ms" and (require_positive or (math.isfinite(delay) and delay < 0)):
                # Preserve the rejected hint for observers if Retry-After gives no usable delay.
                rejected = delay / divisor, header, None
                continue
            if rejected[0] is not None and (not math.isfinite(delay) or delay < 0 or (require_positive and delay == 0)):
                return rejected
            return delay / divisor, header, None

        # Last, try parsing `retry-after` as a date.
        retry_header = response_headers.get("retry-after")
        try:
            retry_date_tuple = email.utils.parsedate_tz(retry_header)
            if retry_date_tuple is None:
                return rejected

            # Only dates exposed by a rejected millisecond hint need the stricter check.
            checked = (retry_header or "").strip(" \t") if rejected[0] is not None else None
            if checked is not None and checked.find(",") > 3:
                # RFC 850 uses a two-digit year with a rolling 50-year cutoff.
                now = time.gmtime(time.time())
                limit = now.tm_year + 50
                year = limit // 100 * 100 + retry_date_tuple[0] % 100
                if (year, *retry_date_tuple[1:6]) > (limit, *now[1:6]):
                    year -= 100
                retry_date_tuple = (year, *retry_date_tuple[1:])

            retry_date = email.utils.mktime_tz(retry_date_tuple)
            if checked is not None:
                # The mail parser accepts extra text and normalizes impossible dates.
                utc = time.gmtime(retry_date)
                standard = email.utils.formatdate(retry_date, usegmt=True)
                short, day, month, year_text, clock, _ = standard.split()
                weekdays = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
                rfc850 = f"{weekdays[utc.tm_wday]}, {day}-{month}-{year_text[-2:]} {clock} GMT"
                asctime = f"{short[:3]} {month} {day} {clock} {year_text}"
                if checked not in (standard, rfc850, asctime, time.asctime(utc)):
                    return rejected
        except (TypeError, ValueError, OverflowError, OSError):
            return rejected

        delay = float(retry_date - time.time())
        # The duration until an HTTP date shrinks while the policy runs. Preserve
        # its exact result if it corresponds to that date during the calculation.
        if (
            planned_delay is not None
            and planning_started is not None
            and delay <= planned_delay <= retry_date - planning_started
        ):
            return planned_delay, "retry-after", retry_date
        if rejected[0] is not None and (delay < 0 or (require_positive and delay == 0)):
            return rejected
        return delay, "retry-after", retry_date

    @staticmethod
    def _validate_max_retries(value: object) -> None:
        if value is None:
            raise TypeError(
                "max_retries cannot be None. Use 0 to disable retries or a large integer for a larger retry budget."
            )
        if not isinstance(value, int):
            raise TypeError("max_retries must be a non-negative integer")
        if value < 0:
            raise ValueError("max_retries must be a non-negative integer")

    def _calculate_retry_timeout(
        self,
        remaining_retries: int,
        options: FinalRequestOptions,
        response_headers: Optional[httpx2.Headers] = None,
    ) -> float:
        max_retries = options.get_max_retries(self.max_retries)

        # An admitted hint can exceed the default cap or reach its date
        # during the policy. Delegation must not substitute jitter.
        admitted = _retry.admitted_retry_hint.get()
        if admitted is not None and response_headers is admitted[0]:
            return admitted[1]()

        # Honor server-directed delays up to two minutes.
        retry_after = self._parse_retry_after_header(response_headers)
        if retry_after is not None and math.isfinite(retry_after) and 0 < retry_after <= MAX_RETRY_AFTER_DELAY:
            return retry_after

        # Also cap retry count to 1000 to avoid any potential overflows with `pow`
        nb_retries = min(max_retries - remaining_retries, 1000)

        # Apply exponential backoff, but not more than the max.
        sleep_seconds = min(INITIAL_RETRY_DELAY * pow(2.0, nb_retries), MAX_RETRY_DELAY)

        # Reduce the calculated timeout by a random range between 0-25%
        jitter = 1 - 0.25 * random()
        timeout = sleep_seconds * jitter
        return timeout if timeout >= 0 else 0

    def _policy_for_hint(
        self,
        remaining: int,
        options: FinalRequestOptions,
        headers: httpx2.Headers | None,
        pending: _retry.RateLimitWait,
    ) -> float:
        # A streamed retry may need to check the policy before reading the
        # error. Reuse that decision when scheduling the wait.
        if pending.backoff is not None:
            return pending.backoff
        policy = self._calculate_retry_timeout
        if getattr(policy, "__func__", None) is BaseClient._calculate_retry_timeout:
            return 0.0
        retry_at = pending.retry_at
        original_delay = pending.original_delay
        if original_delay is None or headers is None:
            return policy(remaining, options, headers)

        delegated: float | None = None

        def sample_hint() -> float:
            nonlocal delegated
            delegated = original_delay if retry_at is None else max(0.0, retry_at - time.time())
            return delegated

        token = _retry.admitted_retry_hint.set((headers, sample_hint))
        try:
            delay = policy(remaining, options, headers)
        finally:
            _retry.admitted_retry_hint.reset(token)
        # Plain delegation leaves the original hint in control of the wait.
        return 0.0 if delay == delegated else delay

    def _retry_plan(
        self,
        *,
        retries_taken: int,
        max_retries: int,
        options: FinalRequestOptions,
        headers: httpx2.Headers | None,
        observation: _retry.Observation | None,
        report: bool,
        reason: _retry.RetryReason,
    ) -> tuple[float, _retry.RetryEvent | None]:
        remaining_retries = max_retries - retries_taken
        if remaining_retries == 1:
            log.debug("1 retry left")
        else:
            log.debug("%i retries left", remaining_retries)

        if observation is not None and (hint := observation.rate_limit_hint()) is not None:
            # An admitted hint can exceed the default cap or reach its date
            # during a body read. Neither case should fall back to jitter.
            pending = observation.rate_limit_wait
            assert pending is not None
            custom_delay = self._policy_for_hint(remaining_retries, options, headers, pending)
            pending.backoff = None
            server_delay, source = observation.rate_limit_hint() or hint
            timeout = server_delay
            if custom_delay > server_delay:
                timeout, source = custom_delay, "backoff"
                # A longer custom wait is relative, even for an HTTP date.
                pending.original_delay = None
            if not report:
                return timeout, None
        else:
            # Use the same policy hook and jitter sample with or without observers.
            planning_started = time.time() if report and headers is not None else None
            pending = observation.rate_limit_wait if observation is not None else None
            if pending is not None and pending.backoff is not None:
                # Consume the streamed response's sample once. A subsequent
                # failure preparing credentials must choose its own backoff.
                timeout, pending.backoff = pending.backoff, None
            else:
                timeout = self._calculate_retry_timeout(remaining_retries, options, headers)
            if observation is None or not report:
                return timeout, None

            server_delay, source, _ = self._retry_hint(
                headers, planned_delay=timeout, planning_started=planning_started
            )
            if server_delay is not None and not math.isfinite(server_delay):
                server_delay = None
            if server_delay != timeout or not 0 < timeout <= MAX_RETRY_AFTER_DELAY:
                source = "backoff"
        return timeout, observation.retry_event(
            attempt=retries_taken + 1,
            max_retries=max_retries,
            reason=reason,
            server_delay=server_delay,
            planned_delay=timeout,
            source=source,
        )

    def _can_retry(
        self,
        remaining: int,
        body: _RequestBodyReplay,
        observation: _retry.Observation | None,
        response: httpx2.Response | None = None,
    ) -> bool:
        # Never invoke a custom policy when the retry budget is exhausted.
        allowed = remaining > 0
        if allowed:
            pending = observation.rate_limit_wait if observation is not None else None
            if pending is not None and pending.eligible is not None:
                # Reuse the streamed response's decision, even if its body
                # failed to read after the policy refused another attempt.
                allowed, pending.eligible = pending.eligible, None
            elif response is not None:
                allowed = self._should_retry(response)
        if not allowed:
            if observation is not None:
                observation.stop_reason = "retries_exhausted" if remaining <= 0 else "non_retryable"
                if response is not None:
                    # Classify the last response without invoking policy hooks or logging another retry.
                    hint, _, retry_at = self._retry_hint(response.headers)
                    observation.stop_reason = (
                        self._http_stop_reason(response, hint, retry_at) or observation.stop_reason
                    )
            return False
        if not body.rewind_for_retry():
            if observation is not None:
                observation.stop_reason = "streaming_body"
            return False
        if response is not None and observation is not None and observation.rate_limit_wait is None:
            self._track_rate_limit_wait(response, observation)
        return True

    def _remaining_rate_limit_budget(self) -> float:
        deadline = _retry.rate_limit_deadline.get()
        remaining = math.inf if deadline is None else deadline - time.monotonic()
        if isinstance(self, AsyncAPIClient):
            remaining = min(remaining, anyio.current_effective_deadline() - anyio.current_time())
        return remaining

    def _has_rate_limit_deadline(self, response: httpx2.Response) -> bool:
        return response.status_code == 429 and self._remaining_rate_limit_budget() < math.inf

    def _retry_read_timeout(
        self,
        response: httpx2.Response,
        remaining: int,
        options: FinalRequestOptions,
        body: _RequestBodyReplay,
        observation: _retry.Observation | None,
    ) -> float | None:
        # Only the optional read before a viable streamed retry is bounded.
        # Leave terminal reads and custom response readers alone.
        if remaining <= 0 or (
            isinstance(response, httpx2.Response)
            and (
                getattr(response.read, "__func__", None) is not httpx2.Response.read
                or getattr(response.aread, "__func__", None) is not httpx2.Response.aread
            )
        ):
            return None
        self._track_rate_limit_wait(response, observation)
        pending = observation.rate_limit_wait if observation is not None else None
        if pending is None or self._http_stop_reason(response, pending.original_delay, pending.retry_at):
            return None
        if getattr(self._should_retry, "__func__", None) is not BaseClient._should_retry:
            # As for an unbudgeted stream, consult the policy on the actual
            # response before reading it. It may read the response itself.
            pending.eligible = self._should_retry(response)
            if not pending.eligible or response.is_closed:
                return None
        if not body.rewind_for_retry():
            return None
        delay = pending.original_delay
        if delay is None:
            delay = pending.backoff = self._calculate_retry_timeout(remaining, options, response.headers)
        elif pending.retry_at is None or _retry.saved_error_bytes.get() == 0:
            # A relative wait is independent of the read. For a date, defer
            # the policy until after the read so it sees the remaining delay.
            pending.backoff = self._policy_for_hint(remaining, options, response.headers, pending)
        delay, left = _retry.wait_budget(delay, pending.retry_at, self._remaining_rate_limit_budget)
        slack = left - max(delay, pending.backoff or 0.0)
        return min(0.025, slack / 2) if slack > 0 else None

    def _track_rate_limit_wait(self, response: httpx2.Response, observation: _retry.Observation | None) -> None:
        if observation is None or observation.rate_limit_wait is not None or response.status_code != 429:
            return
        if observation.deferred_wait is not None:
            observation.activate_wait()
            return
        bounded = self._has_rate_limit_deadline(response)
        if not bounded and not isinstance(self, AsyncAPIClient):
            return
        # Retain a positive date even if reading the body takes us past it.
        delay, source, retry_at = self._retry_hint(response.headers)
        if delay is None or not math.isfinite(delay) or delay <= 0:
            delay, source, retry_at = None, "backoff", None

        def reject() -> NoReturn:
            raise self._make_status_error_from_response(response) from None

        # The policy may fail before the caller finishes reading this response.
        observation.status_code, observation.request_id = 429, response.headers.get("x-request-id")
        wait = _retry.RateLimitWait(
            self._remaining_rate_limit_budget, delay, source, retry_at, observation.request_id, reject
        )
        if bounded:
            observation.rate_limit_wait = wait
        else:
            # The first deadline can appear before the next API dispatch.
            # Keep the response without changing the unbounded retry policy.
            observation.deferred_wait = wait

    def _should_retry(self, response: httpx2.Response) -> bool:
        retry_at = None
        if (
            response.status_code == 429
            and getattr(self._parse_retry_after_header, "__func__", None) is BaseClient._parse_retry_after_header
        ):
            retry_after, _, retry_at = self._retry_hint(response.headers)
        else:
            retry_after = self._parse_retry_after_header(response.headers)
        reason = self._http_stop_reason(response, retry_after, retry_at)
        if reason == "retry_delay_exceeded":
            log.debug("Not retrying because the server's delay of %s seconds exceeds the retry limit", retry_after)
        elif response.headers.get("x-should-retry") == "true":
            log.debug("Retrying as header `x-should-retry` is set to `true`")
        elif response.headers.get("x-should-retry") == "false":
            log.debug("Not retrying as header `x-should-retry` is set to `false`")
        elif reason is None:
            log.debug("Retrying due to status code %i", response.status_code)
        else:
            log.debug("Not retrying")
        return reason is None

    def _http_stop_reason(
        self, response: httpx2.Response, retry_after: float | None, retry_at: float | None = None
    ) -> _retry.StopReason | None:
        # A stop applies regardless of the delay. A positive hint still respects the delay cap.
        should_retry = response.headers.get("x-should-retry")
        if should_retry == "false":
            return "non_retryable"

        if retry_after is not None and math.isfinite(retry_after) and retry_after > 0:
            if response.status_code == 429:
                delay, remaining = _retry.wait_budget(retry_after, retry_at, self._remaining_rate_limit_budget)
                if delay >= remaining:
                    return "retry_delay_exceeded"
                if _retry.rate_limit_deadline.get() is not None:
                    return None
            if retry_after > MAX_RETRY_AFTER_DELAY:
                return "retry_delay_exceeded"

        if should_retry == "true":
            return None

        if response.status_code in (408, 409, 429) or response.status_code >= 500:
            return None
        return "non_retryable"

    def _handle_incomplete_read(
        self,
        request: httpx2.Request,
        response: httpx2.Response,
        observation: _retry.Observation | None,
        error: BaseException,
    ) -> None:
        if not isinstance(error, request_exceptions()):
            return
        if observation is not None:
            observation.status_code = response.status_code
            observation.request_id = response.headers.get("x-request-id")

        # Only headers can stop a transport retry. Even a 200 can fail mid-read.
        hint, _, retry_at = self._retry_hint(response.headers)
        reason = self._http_stop_reason(response, hint, retry_at)

        def reject() -> NoReturn:
            if isinstance(error, timeout_exceptions()):
                raise APITimeoutError(request=request) from error
            raise APIConnectionError(request=request) from error

        if reason != "retry_delay_exceeded" and response.headers.get("x-should-retry") != "false":
            pending = observation.rate_limit_wait if observation is not None else None
            if pending is not None:
                pending.reject = reject
            elif observation is not None and observation.deferred_wait is not None:
                observation.deferred_wait.reject = reject
            if pending is not None or (hint is not None and math.isfinite(hint) and hint > 0):
                raise _ReadErrorWithRetryAfter(error, response.headers) from error
            return
        if observation is not None:
            observation.stop_reason = reason or "non_retryable"
        reject()

    def _prepare_transport_retry(
        self,
        request: httpx2.Request,
        error: Exception,
        remaining: int,
        body: _RequestBodyReplay,
        observation: _retry.Observation | None,
    ) -> tuple[_retry.RetryReason, httpx2.Headers | None]:
        headers = None
        if isinstance(error, _ReadErrorWithRetryAfter):
            headers = error.retry_headers
            error = error.error
        elif observation is not None and observation.rate_limit_wait is not None:
            # Incomplete reads of the current 429 took the branch above.
            # A policy error is not a failed send. Credential preparation
            # clears the status before the next attempt.
            if observation.status_code == 429:
                raise error
            observation.check_retry()
        log.debug("Encountered exception: %s", type(error).__name__)
        timeout = isinstance(error, timeout_exceptions())
        if self._can_retry(remaining, body, observation):
            return ("timeout" if timeout else "connection"), headers
        if timeout:
            raise APITimeoutError(request=request) from error
        raise APIConnectionError(request=request) from error

    def _idempotency_key(self) -> str:
        return f"stainless-python-retry-{uuid.uuid4()}"


class _DefaultHttpxClient(httpx2.Client):
    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
        kwargs.setdefault("limits", DEFAULT_CONNECTION_LIMITS)
        kwargs.setdefault("follow_redirects", True)
        super().__init__(**kwargs)


if TYPE_CHECKING:
    DefaultHttpxClient = httpx2.Client
    """An alias to `httpx2.Client` that provides the same defaults that this SDK
    uses internally.

    This is useful because overriding the `http_client` with your own instance of
    `httpx2.Client` will result in HTTPX2's defaults being used, not ours.
    """
else:
    DefaultHttpxClient = _DefaultHttpxClient


class SyncHttpxClientWrapper(DefaultHttpxClient):
    def __del__(self) -> None:
        if self.is_closed:
            return

        try:
            self.close()
        except Exception:
            pass


class SyncAPIClient(BaseClient[httpx2.Client, Stream[Any]]):
    _on_retry: _retry.RetryCallback | None = None
    _on_call_finished: _retry.CallFinishedCallback | None = None
    _client: httpx2.Client
    _default_stream_cls: type[Stream[Any]] | None = None

    def __init__(
        self,
        *,
        version: str,
        base_url: str | URL,
        max_retries: int = DEFAULT_MAX_RETRIES,
        timeout: float | Timeout | None | NotGiven = not_given,
        http_client: httpx2.Client | None = None,
        custom_headers: Mapping[str, str] | None = None,
        custom_query: Mapping[str, object] | None = None,
        _strict_response_validation: bool,
    ) -> None:
        if not is_given(timeout):
            # if the user passed in a custom http client with a non-default
            # timeout set then we use that timeout.

            # note: there is an edge case here where the user passes in a client
            # where they've explicitly set the timeout to match the default timeout
            # as this check is structural, meaning that we'll think they didn't
            # pass in a timeout and will ignore it
            client_timeout = normalize_httpx_timeout(http_client.timeout) if http_client else None
            if http_client and client_timeout != HTTPX_DEFAULT_TIMEOUT:
                timeout = client_timeout
            else:
                timeout = DEFAULT_TIMEOUT

        if (
            http_client is not None
            and not is_httpx2_sync_client(http_client)
            and not is_legacy_httpx_sync_client(http_client)
        ):
            raise TypeError(
                "Invalid `http_client` argument; Expected an instance of `httpx.Client` or `httpx2.Client` "
                f"but got {type(http_client)}"
            )

        super().__init__(
            version=version,
            timeout=timeout,
            base_url=base_url,
            max_retries=max_retries,
            custom_query=custom_query,
            custom_headers=custom_headers,
            _strict_response_validation=_strict_response_validation,
        )
        self._client = http_client or SyncHttpxClientWrapper(
            base_url=base_url,
            timeout=timeout,
        )

    def is_closed(self) -> bool:
        return self._client.is_closed

    def close(self) -> None:
        """Close the underlying HTTPX client.

        The client will *not* be usable after this.
        """
        # If an error is thrown while constructing a client, self._client
        # may not be present
        if hasattr(self, "_client"):
            self._client.close()

    def __enter__(self: _T) -> _T:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def _prepare_options(
        self,
        options: FinalRequestOptions,  # noqa: ARG002
    ) -> FinalRequestOptions:
        """Hook for mutating the given options"""
        return options

    def _prepare_request(
        self,
        request: httpx2.Request,  # noqa: ARG002
    ) -> None:
        """This method is used as a callback for mutating the `Request` object
        after it has been constructed.
        This is useful for cases where you want to add certain headers based off of
        the request properties, e.g. `url`, `method` etc.
        """
        return None

    def _send_request(
        self,
        request: httpx2.Request,
        *,
        stream: bool,
        observation: _retry.Observation | None = None,
        **kwargs: Unpack[HttpxSendArgs],
    ) -> httpx2.Response:
        if observation is not None:
            observation.begin_attempt()
        send = self._client.send
        buffer = not stream and uses_default_send(send)
        response = send(request, stream=stream or buffer, **kwargs)
        if buffer:
            self._read_buffered_response(request, response, observation)
        return response

    def _read_buffered_response(
        self,
        request: httpx2.Request,
        response: httpx2.Response,
        observation: _retry.Observation | None,
        retry_read_timeout: float | None = None,
    ) -> None:
        try:
            self._track_rate_limit_wait(response, observation)
            if retry_read_timeout is None:
                response.read()
            else:
                _read_for_retry(response, retry_read_timeout)
        except BaseException as error:
            with suppress(Exception):
                response.close()
            self._handle_incomplete_read(request, response, observation, error)
            raise

    @overload
    def request(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: Literal[True],
        stream_cls: Type[_StreamT],
    ) -> _StreamT: ...

    @overload
    def request(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: Literal[False] = False,
    ) -> ResponseT: ...

    @overload
    def request(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: bool = False,
        stream_cls: Type[_StreamT] | None = None,
    ) -> ResponseT | _StreamT: ...

    def request(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: bool = False,
        stream_cls: type[_StreamT] | None = None,
    ) -> ResponseT | _StreamT:
        observed = self._on_retry is not None or self._on_call_finished is not None or _wants_raw_response(options)
        observation = _retry.observe(self, observed)
        try:
            result, response = self._request_with_retries(
                cast_to, options, stream=stream, stream_cls=stream_cls, observation=observation
            )
        except BaseException as exc:
            if self._on_call_finished is not None and observation is not None:
                cancelled = isinstance(
                    exc, (KeyboardInterrupt, asyncio.CancelledError, concurrent.futures.CancelledError)
                )
                _retry.notify(self._on_call_finished, observation.finish("cancelled" if cancelled else "error"))
            raise
        summary = _finish_success(observation, result)
        if self._on_call_finished is not None and summary is not None:
            try:
                _retry.notify(self._on_call_finished, summary)
            except BaseException:
                # An interrupted callback prevents the caller from taking ownership of a live stream.
                with suppress(Exception):
                    response.close()
                raise
        return result

    def _request_with_retries(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: bool,
        stream_cls: type[_StreamT] | None,
        observation: _retry.Observation | None,
    ) -> tuple[ResponseT | _StreamT, httpx2.Response]:
        cast_to = self._maybe_override_cast_to(cast_to, options)

        # create a copy of the options we were given so that if the
        # options are mutated later & we then retry, the retries are
        # given the original options
        input_options = model_copy(options)
        if input_options.idempotency_key is None and input_options.method.lower() != "get":
            # ensure the idempotency key is reused between requests
            input_options.idempotency_key = self._idempotency_key()

        response: httpx2.Response | None = None
        max_retries = input_options.get_max_retries(self.max_retries)
        self._validate_max_retries(max_retries)

        retries_taken = 0
        for retries_taken in range(max_retries + 1):
            if observation is not None:
                observation.reset_response()
            options = model_copy(input_options)
            options = self._prepare_options(options)
            request_body_replay = _RequestBodyReplay(options)

            remaining_retries = max_retries - retries_taken
            request = self._build_request(options, retries_taken=retries_taken)
            self._prepare_request(request)

            kwargs: _SendRequestArgs = {}
            if observation is not None:
                kwargs["observation"] = observation
            custom_auth = self._custom_auth(options.security)
            if custom_auth is not None:
                kwargs["auth"] = (
                    normalize_httpx2_auth(custom_auth)
                    if is_httpx2_sync_client(self._client)
                    else normalize_legacy_httpx_auth(custom_auth)
                )

            if options.follow_redirects is not None:
                kwargs["follow_redirects"] = options.follow_redirects

            log.debug("Sending HTTP Request: %s", get_http_method_for_logging(request.method))

            response = None
            try:
                response = self._send_request(
                    request,
                    stream=stream or self._should_stream_response_body(request=request),
                    **kwargs,
                )
                if not response.is_closed and self._has_rate_limit_deadline(response):
                    with _close_on_retry_error(response):
                        timeout = self._retry_read_timeout(
                            response, remaining_retries, input_options, request_body_replay, observation
                        )
                    if not response.is_closed:
                        self._read_buffered_response(request, response, observation, timeout)
            except OpenAIError:
                raise
            except (_ReadErrorWithRetryAfter, *request_exceptions()) as err:
                reason, headers = self._prepare_transport_retry(
                    request, err, remaining_retries, request_body_replay, observation
                )
                self._sleep_for_retry(
                    retries_taken=retries_taken,
                    observation=observation,
                    reason=reason,
                    max_retries=max_retries,
                    options=input_options,
                    headers=headers,
                )
                continue

            log.debug(
                "HTTP Response: %s %i",
                get_http_method_for_logging(request.method),
                response.status_code,
            )
            log.debug("request_id: %s", response.headers.get("x-request-id"))
            if observation is not None:
                observation.status_code = response.status_code
                observation.request_id = response.headers.get("x-request-id")

            try:
                response.raise_for_status()
            except status_exceptions() as err:  # thrown on 4xx and 5xx status code
                log.debug("Encountered an HTTP status error: %i", response.status_code)

                with _close_on_retry_error(err.response):
                    retry = self._can_retry(remaining_retries, request_body_replay, observation, err.response)
                if retry:
                    err.response.close()
                    self._sleep_for_retry(
                        retries_taken=retries_taken,
                        observation=observation,
                        reason="http",
                        max_retries=max_retries,
                        options=input_options,
                        headers=response.headers,
                    )
                    continue

                # If the response is streamed then we need to explicitly read the response
                # to completion before attempting to access the response text.
                if not err.response.is_closed:
                    err.response.read()

                log.debug("Re-raising status error")
                raise self._make_status_error_from_response(err.response) from None

            break

        assert response is not None, "could not resolve response (should never happen)"
        result = self._process_response(
            cast_to=cast_to,
            options=options,
            response=response,
            stream=stream,
            stream_cls=stream_cls,
            retries_taken=retries_taken,
        )
        return result, response

    def _sleep_for_retry(
        self,
        *,
        retries_taken: int,
        max_retries: int,
        options: FinalRequestOptions,
        headers: httpx2.Headers | None,
        observation: _retry.Observation | None,
        reason: _retry.RetryReason,
    ) -> None:
        timeout, event = self._retry_plan(
            retries_taken=retries_taken,
            max_retries=max_retries,
            options=options,
            headers=headers,
            observation=observation,
            report=self._on_retry is not None,
            reason=reason,
        )
        if observation is not None and observation.rate_limit_wait is not None:
            observation.checked_wait(timeout)
        log.info("Retrying request in %f seconds (retry %i of %s)", timeout, retries_taken + 1, max_retries)
        if self._on_retry is not None and event is not None:
            _retry.notify(self._on_retry, event)

        if observation is None:
            time.sleep(timeout)
        else:
            with observation.measure_wait(timeout) as wait:
                time.sleep(wait)

    def _process_response(
        self,
        *,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        response: httpx2.Response,
        stream: bool,
        stream_cls: type[Stream[Any]] | type[AsyncStream[Any]] | None,
        retries_taken: int = 0,
    ) -> ResponseT:
        if response.request.headers.get(RAW_RESPONSE_HEADER) == "true":
            return cast(
                ResponseT,
                LegacyAPIResponse(
                    raw=response,
                    client=self,
                    cast_to=cast_to,
                    stream=stream,
                    stream_cls=stream_cls,
                    options=options,
                    retries_taken=retries_taken,
                ),
            )

        origin = get_origin(cast_to) or cast_to

        if (
            inspect.isclass(origin)
            and issubclass(origin, BaseAPIResponse)
            # we only want to actually return the custom BaseAPIResponse class if we're
            # returning the raw response, or if we're not streaming SSE, as if we're streaming
            # SSE then `cast_to` doesn't actively reflect the type we need to parse into
            and (not stream or bool(response.request.headers.get(RAW_RESPONSE_HEADER)))
        ):
            if not issubclass(origin, APIResponse):
                raise TypeError(f"API Response types must subclass {APIResponse}; Received {origin}")

            response_cls = cast("type[BaseAPIResponse[Any]]", cast_to)
            return cast(
                ResponseT,
                response_cls(
                    raw=response,
                    client=self,
                    cast_to=extract_response_type(response_cls),
                    stream=stream,
                    stream_cls=stream_cls,
                    options=options,
                    retries_taken=retries_taken,
                ),
            )

        if cast_to in http_response_types():
            return cast(ResponseT, response)

        api_response = APIResponse(
            raw=response,
            client=self,
            cast_to=cast_to,
            stream=stream,
            stream_cls=stream_cls,
            options=options,
            retries_taken=retries_taken,
        )
        if bool(response.request.headers.get(RAW_RESPONSE_HEADER)):
            return cast(ResponseT, api_response)

        return api_response.parse()

    def _request_api_list(
        self,
        model: Type[object],
        page: Type[SyncPageT],
        options: FinalRequestOptions,
    ) -> SyncPageT:
        def _parser(resp: SyncPageT) -> SyncPageT:
            resp._set_private_attributes(
                client=self,
                model=model,
                options=options,
            )
            return resp

        options.post_parser = _parser

        return self.request(page, options, stream=False)

    @overload
    def get(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        options: RequestOptions = {},
        stream: Literal[False] = False,
    ) -> ResponseT: ...

    @overload
    def get(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        options: RequestOptions = {},
        stream: Literal[True],
        stream_cls: type[_StreamT],
    ) -> _StreamT: ...

    @overload
    def get(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        options: RequestOptions = {},
        stream: bool,
        stream_cls: type[_StreamT] | None = None,
    ) -> ResponseT | _StreamT: ...

    def get(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        options: RequestOptions = {},
        stream: bool = False,
        stream_cls: type[_StreamT] | None = None,
    ) -> ResponseT | _StreamT:
        opts = FinalRequestOptions.construct(method="get", url=path, **options)
        # Preserve the response type through the dynamically selected request overload.
        return cast(ResponseT, self.request(cast_to, opts, stream=stream, stream_cls=stream_cls))

    @overload
    def post(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: BinaryTypes | None = None,
        options: RequestOptions = {},
        files: RequestFiles | None = None,
        stream: Literal[False] = False,
    ) -> ResponseT: ...

    @overload
    def post(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: BinaryTypes | None = None,
        options: RequestOptions = {},
        files: RequestFiles | None = None,
        stream: Literal[True],
        stream_cls: type[_StreamT],
    ) -> _StreamT: ...

    @overload
    def post(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: BinaryTypes | None = None,
        options: RequestOptions = {},
        files: RequestFiles | None = None,
        stream: bool,
        stream_cls: type[_StreamT] | None = None,
    ) -> ResponseT | _StreamT: ...

    def post(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: BinaryTypes | None = None,
        options: RequestOptions = {},
        files: RequestFiles | None = None,
        stream: bool = False,
        stream_cls: type[_StreamT] | None = None,
    ) -> ResponseT | _StreamT:
        if body is not None and content is not None:
            raise TypeError("Passing both `body` and `content` is not supported")
        if files is not None and content is not None:
            raise TypeError("Passing both `files` and `content` is not supported")
        if isinstance(body, bytes):
            warnings.warn(
                "Passing raw bytes as `body` is deprecated and will be removed in a future version. "
                "Please pass raw bytes via the `content` parameter instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        opts = FinalRequestOptions.construct(
            method="post", url=path, json_data=body, content=content, files=to_httpx_files(files), **options
        )
        return cast(ResponseT, self.request(cast_to, opts, stream=stream, stream_cls=stream_cls))

    def patch(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: BinaryTypes | None = None,
        files: RequestFiles | None = None,
        options: RequestOptions = {},
    ) -> ResponseT:
        if body is not None and content is not None:
            raise TypeError("Passing both `body` and `content` is not supported")
        if files is not None and content is not None:
            raise TypeError("Passing both `files` and `content` is not supported")
        if isinstance(body, bytes):
            warnings.warn(
                "Passing raw bytes as `body` is deprecated and will be removed in a future version. "
                "Please pass raw bytes via the `content` parameter instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        opts = FinalRequestOptions.construct(
            method="patch", url=path, json_data=body, content=content, files=to_httpx_files(files), **options
        )
        return self.request(cast_to, opts)

    def put(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: BinaryTypes | None = None,
        files: RequestFiles | None = None,
        options: RequestOptions = {},
    ) -> ResponseT:
        if body is not None and content is not None:
            raise TypeError("Passing both `body` and `content` is not supported")
        if files is not None and content is not None:
            raise TypeError("Passing both `files` and `content` is not supported")
        if isinstance(body, bytes):
            warnings.warn(
                "Passing raw bytes as `body` is deprecated and will be removed in a future version. "
                "Please pass raw bytes via the `content` parameter instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        opts = FinalRequestOptions.construct(
            method="put", url=path, json_data=body, content=content, files=to_httpx_files(files), **options
        )
        return self.request(cast_to, opts)

    def delete(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: BinaryTypes | None = None,
        options: RequestOptions = {},
    ) -> ResponseT:
        if body is not None and content is not None:
            raise TypeError("Passing both `body` and `content` is not supported")
        if isinstance(body, bytes):
            warnings.warn(
                "Passing raw bytes as `body` is deprecated and will be removed in a future version. "
                "Please pass raw bytes via the `content` parameter instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        opts = FinalRequestOptions.construct(method="delete", url=path, json_data=body, content=content, **options)
        return self.request(cast_to, opts)

    def get_api_list(
        self,
        path: str,
        *,
        model: Type[object],
        page: Type[SyncPageT],
        body: Body | None = None,
        options: RequestOptions = {},
        method: str = "get",
    ) -> SyncPageT:
        opts = FinalRequestOptions.construct(method=method, url=path, json_data=body, **options)
        return self._request_api_list(model, page, opts)


class _DefaultAsyncHttpxClient(httpx2.AsyncClient):
    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
        kwargs.setdefault("limits", DEFAULT_CONNECTION_LIMITS)
        kwargs.setdefault("follow_redirects", True)
        super().__init__(**kwargs)


class _InstalledAioHttpClient(Httpx2AiohttpClient):
    def __init__(self, **kwargs: Any) -> None:
        # Load the optional transport only when constructing this client.
        try:
            from ._vendor.httpx_aiohttp import AiohttpTransport  # noqa: F401
        except ImportError:
            raise RuntimeError(
                "To use the aiohttp client you must have installed the package with the `aiohttp` extra"
            ) from None

        kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
        kwargs.setdefault("limits", DEFAULT_CONNECTION_LIMITS)
        kwargs.setdefault("follow_redirects", True)
        super().__init__(**kwargs)


if TYPE_CHECKING:
    DefaultAsyncHttpxClient = httpx2.AsyncClient
    """An alias to `httpx2.AsyncClient` that provides the same defaults that this SDK
    uses internally.

    This is useful because overriding the `http_client` with your own instance of
    `httpx2.AsyncClient` will result in HTTPX2's defaults being used, not ours.
    """

    DefaultAioHttpClient = httpx2.AsyncClient
    """An alias to `httpx2.AsyncClient` that changes the default HTTP transport to `aiohttp`."""
else:
    DefaultAsyncHttpxClient = _DefaultAsyncHttpxClient
    DefaultAioHttpClient = _InstalledAioHttpClient


class AsyncHttpxClientWrapper(DefaultAsyncHttpxClient):
    def __del__(self) -> None:
        if self.is_closed:
            return

        try:
            # TODO(someday): support non asyncio runtimes here
            asyncio.get_running_loop().create_task(self.aclose())
        except Exception:
            pass


class AsyncAPIClient(BaseClient[httpx2.AsyncClient, AsyncStream[Any]]):
    _on_retry: _retry.AsyncRetryCallback | None = None
    _on_call_finished: _retry.AsyncCallFinishedCallback | None = None
    _client: httpx2.AsyncClient
    _default_stream_cls: type[AsyncStream[Any]] | None = None

    def __init__(
        self,
        *,
        version: str,
        base_url: str | URL,
        _strict_response_validation: bool,
        max_retries: int = DEFAULT_MAX_RETRIES,
        timeout: float | Timeout | None | NotGiven = not_given,
        http_client: httpx2.AsyncClient | None = None,
        custom_headers: Mapping[str, str] | None = None,
        custom_query: Mapping[str, object] | None = None,
    ) -> None:
        if not is_given(timeout):
            # if the user passed in a custom http client with a non-default
            # timeout set then we use that timeout.

            # note: there is an edge case here where the user passes in a client
            # where they've explicitly set the timeout to match the default timeout
            # as this check is structural, meaning that we'll think they didn't
            # pass in a timeout and will ignore it
            client_timeout = normalize_httpx_timeout(http_client.timeout) if http_client else None
            if http_client and client_timeout != HTTPX_DEFAULT_TIMEOUT:
                timeout = client_timeout
            else:
                timeout = DEFAULT_TIMEOUT

        if (
            http_client is not None
            and not is_httpx2_async_client(http_client)
            and not is_legacy_httpx_async_client(http_client)
        ):
            raise TypeError(
                "Invalid `http_client` argument; Expected an instance of `httpx.AsyncClient` or "
                f"`httpx2.AsyncClient` but got {type(http_client)}"
            )

        super().__init__(
            version=version,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            custom_query=custom_query,
            custom_headers=custom_headers,
            _strict_response_validation=_strict_response_validation,
        )
        self._client = http_client or AsyncHttpxClientWrapper(
            base_url=base_url,
            timeout=timeout,
        )

    def is_closed(self) -> bool:
        return self._client.is_closed

    async def close(self) -> None:
        """Close the underlying HTTPX client.

        The client will *not* be usable after this.
        """
        await self._client.aclose()

    async def __aenter__(self: _T) -> _T:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        await self.close()

    async def _prepare_options(
        self,
        options: FinalRequestOptions,  # noqa: ARG002
    ) -> FinalRequestOptions:
        """Hook for mutating the given options"""
        return options

    async def _prepare_request(
        self,
        request: httpx2.Request,  # noqa: ARG002
    ) -> None:
        """This method is used as a callback for mutating the `Request` object
        after it has been constructed.
        This is useful for cases where you want to add certain headers based off of
        the request properties, e.g. `url`, `method` etc.
        """
        return None

    async def _send_request(
        self,
        request: httpx2.Request,
        *,
        stream: bool,
        observation: _retry.Observation | None = None,
        **kwargs: Unpack[HttpxSendArgs],
    ) -> httpx2.Response:
        if observation is not None:
            await observation.begin_async_attempt()
        send = self._client.send
        buffer = not stream and uses_default_send(send)
        response = await send(request, stream=stream or buffer, **kwargs)
        if buffer:
            await self._read_buffered_response(request, response, observation)
        return response

    def _track_buffered_rate_limit(
        self, request: httpx2.Request, response: httpx2.Response, observation: _retry.Observation | None
    ) -> _retry.Observation | None:
        # AnyIO can acquire a deadline during the send or while reading the
        # response. Save the wait on the same attempt in either case.
        if observation is None and response.status_code == 429:
            send = _retry.unobserved_send.get()
            if send is not None and send.request is request:
                send.observation = observation = _retry.Observation()
        self._track_rate_limit_wait(response, observation)
        return observation

    async def _read_buffered_response(
        self,
        request: httpx2.Request,
        response: httpx2.Response,
        observation: _retry.Observation | None,
        retry_read_timeout: float | None = None,
    ) -> None:
        try:
            observation = self._track_buffered_rate_limit(request, response, observation)
            if retry_read_timeout is None:
                await response.aread()
            else:
                with anyio.move_on_after(retry_read_timeout) as capture, suppress(_CaptureExpired):
                    with _capture_for_retry(response) as append:
                        async with aclosing(response.aiter_bytes()) as chunks:
                            async for chunk in chunks:
                                append(chunk)
                if capture.cancelled_caught or not response.is_closed:
                    await response.aclose()
                    await anyio.lowlevel.checkpoint_if_cancelled()
        except BaseException as error:
            with anyio.CancelScope(shield=True), suppress(Exception):
                await response.aclose()
            if isinstance(error, request_exceptions()):
                observation = self._track_buffered_rate_limit(request, response, observation)
            self._handle_incomplete_read(request, response, observation, error)
            raise

    @overload
    async def request(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: Literal[False] = False,
    ) -> ResponseT: ...

    @overload
    async def request(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: Literal[True],
        stream_cls: type[_AsyncStreamT],
    ) -> _AsyncStreamT: ...

    @overload
    async def request(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: bool,
        stream_cls: type[_AsyncStreamT] | None = None,
    ) -> ResponseT | _AsyncStreamT: ...

    async def request(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: bool = False,
        stream_cls: type[_AsyncStreamT] | None = None,
    ) -> ResponseT | _AsyncStreamT:
        observed = self._on_retry is not None or self._on_call_finished is not None or _wants_raw_response(options)
        observation = _retry.observe(self, observed or math.isfinite(anyio.current_effective_deadline()))
        try:
            result, response = await self._request_with_retries(
                cast_to, options, stream=stream, stream_cls=stream_cls, observation=observation
            )
        except BaseException as exc:
            if self._on_call_finished is not None and observation is not None:
                scope_cancelled = isinstance(exc, anyio.get_cancelled_exc_class())
                cancelled = scope_cancelled or isinstance(exc, concurrent.futures.CancelledError)
                # A cancelled AnyIO scope would interrupt the callback at its first await.
                with anyio.CancelScope(shield=scope_cancelled):
                    await _retry.notify_async(
                        self._on_call_finished,
                        observation.finish("cancelled" if cancelled else "error"),
                    )
            raise
        summary = _finish_success(observation, result)
        if self._on_call_finished is not None and summary is not None:
            try:
                await _retry.notify_async(self._on_call_finished, summary)
            except BaseException:
                # An interrupted callback prevents the caller from taking ownership of a live stream.
                with anyio.CancelScope(shield=True), suppress(Exception):
                    await response.aclose()
                raise
        return result

    async def _request_with_retries(
        self,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        *,
        stream: bool,
        stream_cls: type[_AsyncStreamT] | None,
        observation: _retry.Observation | None,
    ) -> tuple[ResponseT | _AsyncStreamT, httpx2.Response]:
        unobserved = observation is None
        if self._platform is None:
            # `get_platform` can make blocking IO calls so we
            # execute it earlier while we are in an async context
            self._platform = await asyncify(get_platform)()

        cast_to = self._maybe_override_cast_to(cast_to, options)

        # create a copy of the options we were given so that if the
        # options are mutated later & we then retry, the retries are
        # given the original options
        input_options = model_copy(options)
        if input_options.idempotency_key is None and input_options.method.lower() != "get":
            # ensure the idempotency key is reused between requests
            input_options.idempotency_key = self._idempotency_key()

        response: httpx2.Response | None = None
        max_retries = input_options.get_max_retries(self.max_retries)
        self._validate_max_retries(max_retries)

        retries_taken = 0
        for retries_taken in range(max_retries + 1):
            if observation is not None:
                observation.reset_response()
            options = model_copy(input_options)
            options = await self._prepare_options(options)
            request_body_replay = _RequestBodyReplay(options, is_async=True)

            remaining_retries = max_retries - retries_taken
            request = self._build_request(options, retries_taken=retries_taken)
            await self._prepare_request(request)

            kwargs: _SendRequestArgs = {}
            if observation is not None and not unobserved:
                kwargs["observation"] = observation
            if self.custom_auth is not None:
                kwargs["auth"] = (
                    normalize_httpx2_auth(self.custom_auth)
                    if is_httpx2_async_client(self._client)
                    else normalize_legacy_httpx_auth(self.custom_auth)
                )

            if options.follow_redirects is not None:
                kwargs["follow_redirects"] = options.follow_redirects

            log.debug("Sending HTTP Request: %s", get_http_method_for_logging(request.method))

            response = None
            try:
                send = _retry.UnobservedSend(request, observation) if unobserved else None
                token = _retry.unobserved_send.set(send) if send is not None else None
                try:
                    response = await self._send_request(
                        request,
                        stream=stream or self._should_stream_response_body(request=request),
                        **kwargs,
                    )
                finally:
                    if token is not None and send is not None:
                        _retry.unobserved_send.reset(token)
                        observation = send.observation
                        # A task started during the send can inherit the slot.
                        send.request = send.observation = None
                if observation is None and response.status_code == 429:
                    observation = _retry.Observation()
                if not response.is_closed and self._has_rate_limit_deadline(response):
                    async with _aclose_on_retry_error(response):
                        timeout = self._retry_read_timeout(
                            response, remaining_retries, input_options, request_body_replay, observation
                        )
                    if not response.is_closed:
                        await self._read_buffered_response(request, response, observation, timeout)
            except OpenAIError:
                raise
            except (_ReadErrorWithRetryAfter, *request_exceptions()) as err:
                reason, headers = self._prepare_transport_retry(
                    request, err, remaining_retries, request_body_replay, observation
                )
                await self._sleep_for_retry(
                    retries_taken=retries_taken,
                    observation=observation,
                    reason=reason,
                    max_retries=max_retries,
                    options=input_options,
                    headers=headers,
                )
                continue

            log.debug(
                "HTTP Response: %s %i",
                get_http_method_for_logging(request.method),
                response.status_code,
            )
            log.debug("request_id: %s", response.headers.get("x-request-id"))
            if observation is not None:
                observation.status_code = response.status_code
                observation.request_id = response.headers.get("x-request-id")

            try:
                response.raise_for_status()
            except status_exceptions() as err:  # thrown on 4xx and 5xx status code
                log.debug("Encountered an HTTP status error: %i", response.status_code)

                async with _aclose_on_retry_error(err.response):
                    if response.status_code == 429:
                        await anyio.lowlevel.checkpoint_if_cancelled()
                    retry = self._can_retry(remaining_retries, request_body_replay, observation, err.response)
                if retry:
                    await err.response.aclose()
                    await self._sleep_for_retry(
                        retries_taken=retries_taken,
                        observation=observation,
                        reason="http",
                        max_retries=max_retries,
                        options=input_options,
                        headers=response.headers,
                    )
                    continue

                # If the response is streamed then we need to explicitly read the response
                # to completion before attempting to access the response text.
                if not err.response.is_closed:
                    await err.response.aread()

                log.debug("Re-raising status error")
                raise self._make_status_error_from_response(err.response) from None

            break

        assert response is not None, "could not resolve response (should never happen)"
        result = await self._process_response(
            cast_to=cast_to,
            options=options,
            response=response,
            stream=stream,
            stream_cls=stream_cls,
            retries_taken=retries_taken,
        )
        return result, response

    async def _sleep_for_retry(
        self,
        *,
        retries_taken: int,
        max_retries: int,
        options: FinalRequestOptions,
        headers: httpx2.Headers | None,
        observation: _retry.Observation | None,
        reason: _retry.RetryReason,
    ) -> None:
        if observation is not None:
            # Closing the response may have introduced a deadline. Check it
            # before choosing a wait or notifying any retry callback.
            observation.activate_wait()
        timeout, event = self._retry_plan(
            retries_taken=retries_taken,
            max_retries=max_retries,
            options=options,
            headers=headers,
            observation=observation,
            report=self._on_retry is not None,
            reason=reason,
        )
        if observation is not None and observation.rate_limit_wait is not None:
            await anyio.lowlevel.checkpoint_if_cancelled()
            observation.checked_wait(timeout)
        log.info("Retrying request in %f seconds (retry %i of %s)", timeout, retries_taken + 1, max_retries)
        if self._on_retry is not None and event is not None:
            await _retry.notify_async(self._on_retry, event)
            if observation is not None and (pending := observation.activate_wait()) and event.status_code == 429:
                # Reuse the selected backoff or a longer relative policy
                # override. An absolute server date may already have passed.
                if event.delay_source == "backoff" and timeout > (event.server_delay or 0.0):
                    pending.original_delay = None
                elif pending.original_delay is not None:
                    timeout = pending.original_delay

        if observation is None:
            await anyio.sleep(timeout)
        else:
            if observation.rate_limit_wait is not None:
                await anyio.lowlevel.checkpoint_if_cancelled()
            with observation.measure_wait(timeout) as wait:
                await anyio.sleep(wait)
            if observation.pending_wait is not None:
                await anyio.lowlevel.checkpoint_if_cancelled()

    async def _process_response(
        self,
        *,
        cast_to: Type[ResponseT],
        options: FinalRequestOptions,
        response: httpx2.Response,
        stream: bool,
        stream_cls: type[Stream[Any]] | type[AsyncStream[Any]] | None,
        retries_taken: int = 0,
    ) -> ResponseT:
        if response.request.headers.get(RAW_RESPONSE_HEADER) == "true":
            return cast(
                ResponseT,
                LegacyAPIResponse(
                    raw=response,
                    client=self,
                    cast_to=cast_to,
                    stream=stream,
                    stream_cls=stream_cls,
                    options=options,
                    retries_taken=retries_taken,
                ),
            )

        origin = get_origin(cast_to) or cast_to

        if (
            inspect.isclass(origin)
            and issubclass(origin, BaseAPIResponse)
            # we only want to actually return the custom BaseAPIResponse class if we're
            # returning the raw response, or if we're not streaming SSE, as if we're streaming
            # SSE then `cast_to` doesn't actively reflect the type we need to parse into
            and (not stream or bool(response.request.headers.get(RAW_RESPONSE_HEADER)))
        ):
            if not issubclass(origin, AsyncAPIResponse):
                raise TypeError(f"API Response types must subclass {AsyncAPIResponse}; Received {origin}")

            response_cls = cast("type[BaseAPIResponse[Any]]", cast_to)
            return cast(
                "ResponseT",
                response_cls(
                    raw=response,
                    client=self,
                    cast_to=extract_response_type(response_cls),
                    stream=stream,
                    stream_cls=stream_cls,
                    options=options,
                    retries_taken=retries_taken,
                ),
            )

        if cast_to in http_response_types():
            return cast(ResponseT, response)

        api_response = AsyncAPIResponse(
            raw=response,
            client=self,
            cast_to=cast_to,
            stream=stream,
            stream_cls=stream_cls,
            options=options,
            retries_taken=retries_taken,
        )
        if bool(response.request.headers.get(RAW_RESPONSE_HEADER)):
            return cast(ResponseT, api_response)

        return await api_response.parse()

    def _request_api_list(
        self,
        model: Type[_T],
        page: Type[AsyncPageT],
        options: FinalRequestOptions,
    ) -> AsyncPaginator[_T, AsyncPageT]:
        return AsyncPaginator(client=self, options=options, page_cls=page, model=model)

    @overload
    async def get(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        options: RequestOptions = {},
        stream: Literal[False] = False,
    ) -> ResponseT: ...

    @overload
    async def get(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        options: RequestOptions = {},
        stream: Literal[True],
        stream_cls: type[_AsyncStreamT],
    ) -> _AsyncStreamT: ...

    @overload
    async def get(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        options: RequestOptions = {},
        stream: bool,
        stream_cls: type[_AsyncStreamT] | None = None,
    ) -> ResponseT | _AsyncStreamT: ...

    async def get(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        options: RequestOptions = {},
        stream: bool = False,
        stream_cls: type[_AsyncStreamT] | None = None,
    ) -> ResponseT | _AsyncStreamT:
        opts = FinalRequestOptions.construct(method="get", url=path, **options)
        return await self.request(cast_to, opts, stream=stream, stream_cls=stream_cls)

    @overload
    async def post(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: AsyncBinaryTypes | None = None,
        files: RequestFiles | None = None,
        options: RequestOptions = {},
        stream: Literal[False] = False,
    ) -> ResponseT: ...

    @overload
    async def post(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: AsyncBinaryTypes | None = None,
        files: RequestFiles | None = None,
        options: RequestOptions = {},
        stream: Literal[True],
        stream_cls: type[_AsyncStreamT],
    ) -> _AsyncStreamT: ...

    @overload
    async def post(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: AsyncBinaryTypes | None = None,
        files: RequestFiles | None = None,
        options: RequestOptions = {},
        stream: bool,
        stream_cls: type[_AsyncStreamT] | None = None,
    ) -> ResponseT | _AsyncStreamT: ...

    async def post(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: AsyncBinaryTypes | None = None,
        files: RequestFiles | None = None,
        options: RequestOptions = {},
        stream: bool = False,
        stream_cls: type[_AsyncStreamT] | None = None,
    ) -> ResponseT | _AsyncStreamT:
        if body is not None and content is not None:
            raise TypeError("Passing both `body` and `content` is not supported")
        if files is not None and content is not None:
            raise TypeError("Passing both `files` and `content` is not supported")
        if isinstance(body, bytes):
            warnings.warn(
                "Passing raw bytes as `body` is deprecated and will be removed in a future version. "
                "Please pass raw bytes via the `content` parameter instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        opts = FinalRequestOptions.construct(
            method="post", url=path, json_data=body, content=content, files=await async_to_httpx_files(files), **options
        )
        return await self.request(cast_to, opts, stream=stream, stream_cls=stream_cls)

    async def patch(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: AsyncBinaryTypes | None = None,
        files: RequestFiles | None = None,
        options: RequestOptions = {},
    ) -> ResponseT:
        if body is not None and content is not None:
            raise TypeError("Passing both `body` and `content` is not supported")
        if files is not None and content is not None:
            raise TypeError("Passing both `files` and `content` is not supported")
        if isinstance(body, bytes):
            warnings.warn(
                "Passing raw bytes as `body` is deprecated and will be removed in a future version. "
                "Please pass raw bytes via the `content` parameter instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        opts = FinalRequestOptions.construct(
            method="patch",
            url=path,
            json_data=body,
            content=content,
            files=await async_to_httpx_files(files),
            **options,
        )
        return await self.request(cast_to, opts)

    async def put(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: AsyncBinaryTypes | None = None,
        files: RequestFiles | None = None,
        options: RequestOptions = {},
    ) -> ResponseT:
        if body is not None and content is not None:
            raise TypeError("Passing both `body` and `content` is not supported")
        if files is not None and content is not None:
            raise TypeError("Passing both `files` and `content` is not supported")
        if isinstance(body, bytes):
            warnings.warn(
                "Passing raw bytes as `body` is deprecated and will be removed in a future version. "
                "Please pass raw bytes via the `content` parameter instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        opts = FinalRequestOptions.construct(
            method="put", url=path, json_data=body, content=content, files=await async_to_httpx_files(files), **options
        )
        return await self.request(cast_to, opts)

    async def delete(
        self,
        path: str,
        *,
        cast_to: Type[ResponseT],
        body: Body | None = None,
        content: AsyncBinaryTypes | None = None,
        options: RequestOptions = {},
    ) -> ResponseT:
        if body is not None and content is not None:
            raise TypeError("Passing both `body` and `content` is not supported")
        if isinstance(body, bytes):
            warnings.warn(
                "Passing raw bytes as `body` is deprecated and will be removed in a future version. "
                "Please pass raw bytes via the `content` parameter instead.",
                DeprecationWarning,
                stacklevel=2,
            )
        opts = FinalRequestOptions.construct(method="delete", url=path, json_data=body, content=content, **options)
        return await self.request(cast_to, opts)

    def get_api_list(
        self,
        path: str,
        *,
        model: Type[_T],
        page: Type[AsyncPageT],
        body: Body | None = None,
        options: RequestOptions = {},
        method: str = "get",
    ) -> AsyncPaginator[_T, AsyncPageT]:
        opts = FinalRequestOptions.construct(method=method, url=path, json_data=body, **options)
        return self._request_api_list(model, page, opts)


def make_request_options(
    *,
    query: Query | None = None,
    extra_headers: Headers | None = None,
    extra_query: Query | None = None,
    extra_body: Body | None = None,
    idempotency_key: str | None = None,
    timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    post_parser: PostParser | NotGiven = not_given,
    security: SecurityOptions | None = None,
    synthesize_event_and_data: bool | None = None,
    stream_mode: Literal["legacy", "events"] | None = None,
) -> RequestOptions:
    """Create a dict of type RequestOptions without keys of NotGiven values."""
    options: RequestOptions = {}
    if extra_headers is not None:
        options["headers"] = extra_headers

    if extra_body is not None:
        options["extra_json"] = cast(AnyMapping, extra_body)

    if query is not None:
        options["params"] = query

    if extra_query is not None:
        options["params"] = {**options.get("params", {}), **extra_query}

    if not isinstance(timeout, NotGiven):
        options["timeout"] = timeout

    if idempotency_key is not None:
        options["idempotency_key"] = idempotency_key

    if is_given(post_parser):
        # Internal request hook deliberately omitted from the public RequestOptions type.
        options["post_parser"] = post_parser  # ty: ignore[invalid-typed-dict-key]

    if security is not None:
        options["security"] = security

    if synthesize_event_and_data is not None:
        options["synthesize_event_and_data"] = synthesize_event_and_data

    if stream_mode is not None:
        options["stream_mode"] = stream_mode

    return options


class ForceMultipartDict(Dict[str, None]):
    def __bool__(self) -> bool:
        return True


class OtherPlatform:
    def __init__(self, name: str) -> None:
        self.name = name

    @override
    def __str__(self) -> str:
        return f"Other:{self.name}"


Platform = Union[
    OtherPlatform,
    Literal[
        "MacOS",
        "Linux",
        "Windows",
        "FreeBSD",
        "OpenBSD",
        "iOS",
        "Android",
        "Unknown",
    ],
]


def get_platform() -> Platform:
    try:
        system = platform.system().lower()
        platform_name = platform.platform().lower()
    except Exception:
        return "Unknown"

    if "iphone" in platform_name or "ipad" in platform_name:
        # Tested using Python3IDE on an iPhone 11 and Pythonista on an iPad 7
        # system is Darwin and platform_name is a string like:
        # - Darwin-21.6.0-iPhone12,1-64bit
        # - Darwin-21.6.0-iPad7,11-64bit
        return "iOS"

    if system == "darwin":
        return "MacOS"

    if system == "windows":
        return "Windows"

    if "android" in platform_name:
        # Tested using Pydroid 3
        # system is Linux and platform_name is a string like 'Linux-5.10.81-android12-9-00001-geba40aecb3b7-ab8534902-aarch64-with-libc'
        return "Android"

    if system == "freebsd":
        return "FreeBSD"

    if system == "openbsd":
        return "OpenBSD"

    if system == "linux":
        try:
            distro_id = platform.freedesktop_os_release().get("ID", "").lower()
        except OSError:
            # This diagnostic header does not require an os-release file.
            distro_id = ""
        if distro_id == "freebsd":
            return "FreeBSD"

        if distro_id == "openbsd":
            return "OpenBSD"

        return "Linux"

    if platform_name:
        return OtherPlatform(platform_name)

    return "Unknown"


@lru_cache(maxsize=None)
def platform_headers(version: str, *, platform: Platform | None) -> Dict[str, str]:
    return {
        "X-Stainless-Lang": "python",
        "X-Stainless-Package-Version": version,
        "X-Stainless-OS": str(platform or get_platform()),
        "X-Stainless-Arch": str(get_architecture()),
        "X-Stainless-Runtime": get_python_runtime(),
        "X-Stainless-Runtime-Version": get_python_version(),
    }


class OtherArch:
    def __init__(self, name: str) -> None:
        self.name = name

    @override
    def __str__(self) -> str:
        return f"other:{self.name}"


Arch = Union[OtherArch, Literal["x32", "x64", "arm", "arm64", "unknown"]]


def get_python_runtime() -> str:
    try:
        return platform.python_implementation()
    except Exception:
        return "unknown"


def get_python_version() -> str:
    try:
        return platform.python_version()
    except Exception:
        return "unknown"


def get_architecture() -> Arch:
    try:
        machine = platform.machine().lower()
    except Exception:
        return "unknown"

    if machine in ("arm64", "aarch64"):
        return "arm64"

    # TODO: untested
    if machine == "arm":
        return "arm"

    if machine == "x86_64":
        return "x64"

    # TODO: untested
    if sys.maxsize <= 2**32:
        return "x32"

    if machine:
        return OtherArch(machine)

    return "unknown"


def _merge_mappings(
    obj1: Mapping[_T_co, Union[_T, Omit]],
    obj2: Mapping[_T_co, Union[_T, Omit]],
) -> Dict[_T_co, _T]:
    """Merge two mappings of the same type, removing any values that are instances of `Omit`.

    In cases with duplicate keys the second mapping takes precedence.
    """
    merged = {**obj1, **obj2}
    return {key: value for key, value in merged.items() if not isinstance(value, Omit)}


def _merge_headers(*mappings: Headers) -> dict[str, str]:
    """Merge headers case-insensitively, with later mappings taking precedence."""
    merged: dict[str, tuple[str, str]] = {}
    for mapping in mappings:
        for name, value in mapping.items():
            normalized_name = name.lower()
            if isinstance(value, Omit):
                merged.pop(normalized_name, None)
            else:
                merged[normalized_name] = (name, value)

    return {name: value for name, value in merged.values()}
