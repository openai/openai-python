from __future__ import annotations

import io
import json
import asyncio
import concurrent.futures
from typing import Any, Iterable, Iterator, AsyncIterable, AsyncIterator, cast
from typing_extensions import override

import httpx2
import pytest

import openai._base_client as base_client
import openai.auth._workload as workload
from openai import (
    OpenAI,
    OAuthError,
    AsyncOpenAI,
    APITimeoutError,
    APIConnectionError,
    AuthenticationError,
    DefaultHttpx2Client,
    DefaultAsyncHttpx2Client,
)
from openai.auth import WorkloadIdentity


def workload_identity(get_token: Any = lambda: "subject-token") -> WorkloadIdentity:
    return {
        "identity_provider_id": "idp_123",
        "service_account_id": "sa_123",
        "provider": {"get_token": get_token, "token_type": "jwt"},
    }


def exchange_payload(access_token: str) -> dict[str, object]:
    return {"access_token": access_token, "expires_in": 3600}


def test_sync_httpx2_workload_exchange_is_native_and_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    exchange_requests: list[Any] = []
    api_requests: list[Any] = []
    provider_calls = 0

    def get_token() -> str:
        nonlocal provider_calls
        provider_calls += 1
        return "subject-token"

    def exchange_handler(request: Any) -> Any:
        exchange_requests.append(request)
        return httpx2.Response(200, request=request, json=exchange_payload("access-token"))

    def exchange_client(**kwargs: Any) -> Any:
        assert kwargs == {"follow_redirects": False}
        return httpx2.Client(transport=httpx2.MockTransport(exchange_handler), trust_env=False)

    def api_handler(request: Any) -> Any:
        api_requests.append(request)
        return httpx2.Response(200, request=request, json={"object": "list", "data": []})

    monkeypatch.setattr(workload, "DefaultHttpx2Client", exchange_client)

    with OpenAI(
        workload_identity=workload_identity(get_token),
        base_url="https://api.example.test/v1",
        http_client=httpx2.Client(transport=httpx2.MockTransport(api_handler), trust_env=False),
        max_retries=0,
    ) as client:
        assert client.models.list().object == "list"
        assert client.models.list().object == "list"

    assert provider_calls == 1
    assert len(exchange_requests) == 1
    assert len(api_requests) == 2
    assert isinstance(exchange_requests[0], httpx2.Request)
    assert str(exchange_requests[0].url) == "https://auth.openai.com/oauth/token"
    assert json.loads(exchange_requests[0].content) == {
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "subject_token": "subject-token",
        "subject_token_type": "urn:ietf:params:oauth:token-type:jwt",
        "identity_provider_id": "idp_123",
        "service_account_id": "sa_123",
    }
    assert all(isinstance(request, httpx2.Request) for request in api_requests)
    assert [request.headers["authorization"] for request in api_requests] == ["Bearer access-token"] * 2


async def test_async_httpx2_workload_401_reexchanges_with_sync_native_client(monkeypatch: pytest.MonkeyPatch) -> None:
    exchange_requests: list[Any] = []
    api_requests: list[Any] = []
    api_authorizations: list[str] = []
    tokens = iter(["access-token-1", "access-token-2"])

    def exchange_handler(request: Any) -> Any:
        exchange_requests.append(request)
        return httpx2.Response(200, request=request, json=exchange_payload(next(tokens)))

    def exchange_client(**kwargs: Any) -> Any:
        assert kwargs == {"follow_redirects": False}
        return httpx2.Client(transport=httpx2.MockTransport(exchange_handler), trust_env=False)

    async def api_handler(request: Any) -> Any:
        api_requests.append(request)
        api_authorizations.append(request.headers["authorization"])
        status_code = 401 if len(api_requests) == 1 else 200
        return httpx2.Response(status_code, request=request, json={"object": "list", "data": []})

    monkeypatch.setattr(workload, "DefaultHttpx2Client", exchange_client)

    async with AsyncOpenAI(
        workload_identity=workload_identity(),
        base_url="https://api.example.test/v1",
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(api_handler), trust_env=False),
        max_retries=0,
    ) as client:
        assert (await client.models.list()).object == "list"

    assert len(exchange_requests) == 2
    assert all(isinstance(request, httpx2.Request) for request in exchange_requests)
    assert len(api_requests) == 2
    assert all(isinstance(request, httpx2.Request) for request in api_requests)
    assert api_authorizations == ["Bearer access-token-1", "Bearer access-token-2"]


def test_sync_httpx2_default_workload_exchange_is_native(monkeypatch: pytest.MonkeyPatch) -> None:
    exchange_requests: list[Any] = []
    api_requests: list[Any] = []

    def exchange_handler(request: Any) -> Any:
        exchange_requests.append(request)
        return httpx2.Response(200, request=request, json=exchange_payload("access-token"))

    def exchange_client(**kwargs: Any) -> Any:
        assert kwargs == {"follow_redirects": False}
        return httpx2.Client(transport=httpx2.MockTransport(exchange_handler), trust_env=False)

    def api_handler(request: Any) -> Any:
        api_requests.append(request)
        return httpx2.Response(200, request=request, json={"object": "list", "data": []})

    def default_client(**kwargs: Any) -> Any:
        return DefaultHttpx2Client(transport=httpx2.MockTransport(api_handler), trust_env=False, **kwargs)

    monkeypatch.setattr(base_client, "SyncHttpxClientWrapper", default_client)
    monkeypatch.setattr(workload, "DefaultHttpx2Client", exchange_client)

    with OpenAI(
        workload_identity=workload_identity(),
        base_url="https://api.example.test/v1",
        max_retries=0,
    ) as client:
        assert isinstance(client._client, httpx2.Client)
        assert client.models.list().object == "list"

    assert len(exchange_requests) == 1
    assert len(api_requests) == 1
    assert isinstance(exchange_requests[0], httpx2.Request)
    assert isinstance(api_requests[0], httpx2.Request)
    assert api_requests[0].headers["authorization"] == "Bearer access-token"


async def test_async_httpx2_default_workload_exchange_is_native(monkeypatch: pytest.MonkeyPatch) -> None:
    exchange_requests: list[Any] = []
    api_requests: list[Any] = []

    def exchange_handler(request: Any) -> Any:
        exchange_requests.append(request)
        return httpx2.Response(200, request=request, json=exchange_payload("access-token"))

    def exchange_client(**kwargs: Any) -> Any:
        assert kwargs == {"follow_redirects": False}
        return httpx2.Client(transport=httpx2.MockTransport(exchange_handler), trust_env=False)

    async def api_handler(request: Any) -> Any:
        api_requests.append(request)
        return httpx2.Response(200, request=request, json={"object": "list", "data": []})

    def default_client(**kwargs: Any) -> Any:
        return DefaultAsyncHttpx2Client(transport=httpx2.MockTransport(api_handler), trust_env=False, **kwargs)

    monkeypatch.setattr(base_client, "AsyncHttpxClientWrapper", default_client)
    monkeypatch.setattr(workload, "DefaultHttpx2Client", exchange_client)

    async with AsyncOpenAI(
        workload_identity=workload_identity(),
        base_url="https://api.example.test/v1",
        max_retries=0,
    ) as client:
        assert isinstance(client._client, httpx2.AsyncClient)
        assert (await client.models.list()).object == "list"

    assert len(exchange_requests) == 1
    assert len(api_requests) == 1
    assert isinstance(exchange_requests[0], httpx2.Request)
    assert isinstance(api_requests[0], httpx2.Request)
    assert api_requests[0].headers["authorization"] == "Bearer access-token"


def test_httpx2_workload_oauth_error_preserves_native_response(monkeypatch: pytest.MonkeyPatch) -> None:
    api_calls = 0

    def exchange_handler(request: Any) -> Any:
        return httpx2.Response(
            401,
            request=request,
            json={"error": "invalid_grant", "error_description": "invalid workload identity"},
        )

    def exchange_client(**kwargs: Any) -> Any:
        assert kwargs == {"follow_redirects": False}
        return httpx2.Client(transport=httpx2.MockTransport(exchange_handler), trust_env=False)

    def api_handler(request: Any) -> Any:
        nonlocal api_calls
        api_calls += 1
        return httpx2.Response(200, request=request, json={"object": "list", "data": []})

    monkeypatch.setattr(workload, "DefaultHttpx2Client", exchange_client)

    with OpenAI(
        workload_identity=workload_identity(),
        base_url="https://api.example.test/v1",
        http_client=httpx2.Client(transport=httpx2.MockTransport(api_handler), trust_env=False),
        max_retries=0,
    ) as client:
        with pytest.raises(OAuthError) as exc_info:
            client.models.list()

    assert exc_info.value.message == "invalid workload identity"
    assert isinstance(exc_info.value.response, httpx2.Response)
    assert isinstance(exc_info.value.request, httpx2.Request)
    assert api_calls == 0


@pytest.mark.parametrize(
    ("failure", "expected"),
    [("timeout", APITimeoutError), ("connection", APIConnectionError)],
)
def test_httpx2_workload_exchange_transport_failure(
    failure: str, expected: type[Exception], monkeypatch: pytest.MonkeyPatch
) -> None:
    def exchange_handler(request: Any) -> Any:
        if failure == "timeout":
            raise httpx2.ReadTimeout("exchange timeout", request=request)
        raise httpx2.ConnectError("exchange unavailable", request=request)

    def exchange_client(**kwargs: Any) -> Any:
        assert kwargs == {"follow_redirects": False}
        return httpx2.Client(transport=httpx2.MockTransport(exchange_handler), trust_env=False)

    def api_handler(request: Any) -> Any:
        return httpx2.Response(200, request=request)

    monkeypatch.setattr(workload, "DefaultHttpx2Client", exchange_client)

    with OpenAI(
        workload_identity=workload_identity(),
        base_url="https://api.example.test/v1",
        http_client=httpx2.Client(transport=httpx2.MockTransport(api_handler)),
        max_retries=0,
    ) as client:
        with pytest.raises(expected) as exc_info:
            client.models.list()

    assert type(exc_info.value.__cause__).__module__ == "httpx2"


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("body", ["one_shot", "mixed", "closed", "binary", "seekable", "cursor", "wrong_reader"])
async def test_subject_token_401_replays_only_rewindable_bodies(
    monkeypatch: pytest.MonkeyPatch, is_async: bool, body: str
) -> None:
    class OneShot(io.BytesIO):
        @override
        def seekable(self) -> bool:
            return False

        @override
        def seek(self, offset: int, whence: int = 0) -> int:
            raise io.UnsupportedOperation("seek")

    first = io.BytesIO(b"first file")
    upload = (OneShot if body in ("one_shot", "mixed") else io.BytesIO)(b"payload")
    if body == "seekable":
        upload.seek(2)
    positions: list[int] = []
    bodies: list[bytes] = []
    exchanges = 0

    def exchange(request: httpx2.Request) -> httpx2.Response:
        nonlocal exchanges
        exchanges += 1
        return httpx2.Response(200, request=request, json=exchange_payload(f"token-{exchanges}"))

    monkeypatch.setattr(
        workload,
        "DefaultHttpx2Client",
        lambda **kwargs: httpx2.Client(transport=httpx2.MockTransport(exchange), trust_env=False, **kwargs),
    )

    # MockTransport reads and caches request.content before invoking its handler.
    class ConsumingTransport(httpx2.BaseTransport, httpx2.AsyncBaseTransport):
        @override
        def handle_request(self, request: httpx2.Request) -> httpx2.Response:
            if request.method == "POST":
                positions.append(upload.tell())
                bodies.append(b"".join(cast(Iterable[bytes], request.stream)))
            return self.respond(request)

        @override
        async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
            if request.method == "POST":
                positions.append(upload.tell())
                bodies.append(b"".join([part async for part in cast(AsyncIterable[bytes], request.stream)]))
            return self.respond(request)

        def respond(self, request: httpx2.Request) -> httpx2.Response:
            if request.method == "GET":
                return httpx2.Response(200, json={"object": "list", "data": []})
            if len(bodies) == 1:
                if body == "closed":
                    upload.close()
                headers = {"x-request-id": "first"}
                if body == "wrong_reader":
                    headers["x-should-retry"] = "true"
                return httpx2.Response(401, headers=headers, json={"error": {"message": "denied"}})
            return httpx2.Response(200, json={"object": "file", "id": "file_123"})

    async def chunks() -> AsyncIterator[bytes]:
        while chunk := upload.read(4):
            yield chunk

    class Cursor:
        # Seeking the backing file cannot restart a single-use iterator.
        seekable = upload.seekable
        seek = upload.seek
        tell = upload.tell

    class SyncChunks(Cursor):
        def __init__(self) -> None:
            self.parts = iter(lambda: upload.read(4), b"")

        def __iter__(self) -> Iterator[bytes]:
            return self.parts

    class AsyncChunks(Cursor):
        def __init__(self) -> None:
            self.parts = chunks()

        def __aiter__(self) -> AsyncIterator[bytes]:
            return self.parts

    class WithRead(AsyncChunks):
        read = upload.read

    class WithAsyncRead(SyncChunks):
        async def aread(self, count: int) -> bytes:
            return upload.read(count)

    client: OpenAI | AsyncOpenAI
    if is_async:
        client = AsyncOpenAI(
            workload_identity=workload_identity(), http_client=httpx2.AsyncClient(transport=ConsumingTransport())
        )
    else:
        client = OpenAI(
            workload_identity=workload_identity(), http_client=httpx2.Client(transport=ConsumingTransport())
        )

    async def send() -> None:
        if isinstance(client, AsyncOpenAI):
            if body == "binary":
                await client.post("/upload", content=chunks(), cast_to=httpx2.Response)
            elif body in ("cursor", "wrong_reader"):
                await client.post(
                    "/upload", content=AsyncChunks() if body == "cursor" else WithRead(), cast_to=httpx2.Response
                )
            elif body == "mixed":
                await client.post("/upload", files={"first": first, "second": upload}, cast_to=httpx2.Response)
            else:
                await client.files.create(file=("sample.txt", upload), purpose="assistants")
        elif body == "binary":
            client.post("/upload", content=iter([b"payload"]), cast_to=httpx2.Response)
        elif body in ("cursor", "wrong_reader"):
            client.post(
                "/upload", content=SyncChunks() if body == "cursor" else WithAsyncRead(), cast_to=httpx2.Response
            )
        elif body == "mixed":
            client.post("/upload", files={"first": first, "second": upload}, cast_to=httpx2.Response)
        else:
            client.files.create(file=("sample.txt", upload), purpose="assistants")

    try:
        if body == "seekable":
            await send()
            assert positions == [2, 2]
            assert len(bodies) == 2 and bodies[0] == bodies[1]
        else:
            with pytest.raises(AuthenticationError) as caught:
                await send()
            assert caught.value.request_id == "first"
            assert len(bodies) == exchanges == 1
            if body == "mixed":
                assert b"first file" in bodies[0]
                assert first.tell() == len(b"first file")
        assert b"payload" in bodies[0]
        if isinstance(client, AsyncOpenAI):
            await client.models.list()
        else:
            client.models.list()
        assert exchanges == 2
    finally:
        if isinstance(client, AsyncOpenAI):
            await client.close()
        else:
            client.close()


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("status", [401, 429])
async def test_closes_stream_on_cancelled_rewind(monkeypatch: pytest.MonkeyPatch, is_async: bool, status: int) -> None:
    rejection = httpx2.Response(status, headers={"retry-after-ms": "1"}, stream=httpx2.ByteStream(b"denied"))
    cancelled = asyncio.CancelledError() if is_async else concurrent.futures.CancelledError()
    sent = False

    class Upload(io.BytesIO):
        @override
        def seek(self, offset: int, whence: int = 0) -> int:
            if sent and status == 401:
                raise cancelled
            return super().seek(offset, whence)

        @override
        def tell(self) -> int:
            if sent and status == 429:
                raise cancelled
            return super().tell()

    def handle(request: httpx2.Request) -> httpx2.Response:
        nonlocal sent
        if request.url.path == "/oauth/token":
            return httpx2.Response(200, json=exchange_payload("token"))
        sent = True
        return rejection

    transport = httpx2.MockTransport(handle)
    monkeypatch.setattr(
        workload, "DefaultHttpx2Client", lambda **kwargs: httpx2.Client(transport=transport, trust_env=False, **kwargs)
    )
    files = {"file": Upload(b"payload")}
    with pytest.raises(type(cancelled)) as caught:
        if is_async:
            async with AsyncOpenAI(
                workload_identity=workload_identity(), http_client=httpx2.AsyncClient(transport=transport)
            ) as async_client:
                await async_client.post("/upload", files=files, cast_to=httpx2.Response, stream=True)
        else:
            with OpenAI(
                workload_identity=workload_identity(), http_client=httpx2.Client(transport=transport)
            ) as client:
                client.post("/upload", files=files, cast_to=httpx2.Response, stream=True)
    assert caught.value is cancelled
    assert rejection.is_closed


@pytest.mark.parametrize("kind", ["list", "tuple", "seekable"])
def test_subject_token_401_preserves_repeatable_binary_content(monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    bodies: list[bytes] = []

    def exchange(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, request=request, json=exchange_payload("token"))

    monkeypatch.setattr(
        workload,
        "DefaultHttpx2Client",
        lambda **kwargs: httpx2.Client(transport=httpx2.MockTransport(exchange), trust_env=False, **kwargs),
    )

    class ConsumingTransport(httpx2.BaseTransport):
        @override
        def handle_request(self, request: httpx2.Request) -> httpx2.Response:
            bodies.append(b"".join(cast(Iterable[bytes], request.stream)))
            return httpx2.Response(401 if len(bodies) == 1 else 200, json={})

    stream = io.BytesIO(b"prefix-payload")
    stream.seek(len(b"prefix-"))
    content = stream if kind == "seekable" else [b"payload"] if kind == "list" else (b"payload",)
    with OpenAI(
        workload_identity=workload_identity(), http_client=httpx2.Client(transport=ConsumingTransport()), max_retries=0
    ) as client:
        assert client.post("/upload", content=content, cast_to=httpx2.Response).status_code == 200
    assert bodies == [b"payload", b"payload"]
