from __future__ import annotations

import os
import gzip
import time
import asyncio
import importlib
import threading
import contextlib
from typing import Any, cast
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from unittest.mock import patch
from typing_extensions import override

import pytest

from openai import OpenAI, AsyncOpenAI, RateLimitError
from openai.lib import rate_limit_retry_budget

pytestmark = pytest.mark.skipif(
    os.environ.get("OPENAI_TEST_LEGACY_HTTPX") != "1", reason="requires the dedicated legacy HTTPX compatibility lane"
)


def test_external_legacy_httpx_client_is_supported() -> None:
    httpx = cast(Any, importlib.import_module("httpx"))

    def handler(request: Any) -> Any:
        return httpx.Response(200, request=request, json={"object": "list", "data": []})

    with OpenAI(
        api_key="test",
        base_url="https://example.test/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler), trust_env=False),
        max_retries=0,
    ) as client:
        assert isinstance(client._client, httpx.Client)
        response = client.models.list()

    assert response.data is not None


async def test_external_legacy_async_httpx_client_is_supported() -> None:
    httpx = cast(Any, importlib.import_module("httpx"))

    async def handler(request: Any) -> Any:
        return httpx.Response(200, request=request, json={"object": "list", "data": []})

    async with AsyncOpenAI(
        api_key="test",
        base_url="https://example.test/v1",
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False),
        max_retries=0,
    ) as client:
        assert isinstance(client._client, httpx.AsyncClient)
        response = await client.models.list()

    assert response.data is not None


@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("outcome", ["recover", "late", "buffered", "terminal", "unfit"])
async def test_optional_retry_copy_does_not_decode_legacy_streams(is_async: bool, outcome: str) -> None:
    httpx = cast(Any, importlib.import_module("httpx"))
    error = b'{"error":{"code":"rate_limit_exceeded"}}'
    headers = {"content-encoding": "gzip", "retry-after-ms": "1", "x-request-id": "limited"}
    if outcome == "terminal":
        headers["x-should-retry"] = "false"
    limited = httpx.Response(429, headers=headers, stream=httpx.ByteStream(gzip.compress(error)))
    if outcome == "buffered":
        limited.read()
    replies = iter([limited, httpx.Response(200, json={})])
    transport = httpx.MockTransport(lambda _: next(replies))

    def on_retry(_: object) -> None:
        if outcome != "recover":
            clock.monotonic.return_value = 11

    with (
        patch("openai._retry.time", wraps=time) as clock,
        patch("openai._base_client.time", clock),
    ):
        clock.monotonic.return_value = 0
        with (
            rate_limit_retry_budget(0 if outcome == "unfit" else 10),
            contextlib.nullcontext() if outcome == "recover" else pytest.raises(RateLimitError) as caught,
        ):
            if is_async:
                async with AsyncOpenAI(
                    api_key="test", http_client=httpx.AsyncClient(transport=transport), on_retry=on_retry
                ) as async_client:
                    async with async_client.models.with_streaming_response.list():
                        pass
            else:
                with OpenAI(api_key="test", http_client=httpx.Client(transport=transport), on_retry=on_retry) as client:
                    with client.models.with_streaming_response.list():
                        pass
    assert limited.is_closed
    assert limited.is_stream_consumed == (outcome not in ("recover", "late"))
    if caught is not None:
        assert caught.value.status_code == 429 and caught.value.request_id == "limited"
        if outcome == "late":
            assert caught.value.code is None and caught.value.body is None
        else:
            assert caught.value.code == "rate_limit_exceeded" and caught.value.response.content == error


async def test_external_legacy_aiohttp_client_is_supported() -> None:
    httpx = cast(Any, importlib.import_module("httpx"))
    HttpxAiohttpClient = cast(Any, importlib.import_module("httpx_aiohttp")).HttpxAiohttpClient

    class ModelsHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"object":"list","data":[]}')

        @override
        def log_message(self, format: str, *_args: object) -> None:  # noqa: A002
            return None

    server = ThreadingHTTPServer(("127.0.0.1", 0), ModelsHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        async with AsyncOpenAI(
            api_key="test",
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            http_client=HttpxAiohttpClient(),
            max_retries=0,
        ) as client:
            assert isinstance(client._client, httpx.AsyncClient)
            response = await client.models.list()
    finally:
        await asyncio.to_thread(server.shutdown)
        thread.join()
        server.server_close()

    assert response.data is not None
