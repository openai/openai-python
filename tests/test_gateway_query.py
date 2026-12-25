from __future__ import annotations

import json

import httpx2
import pytest

import openai
from openai import OpenAI, AsyncOpenAI

_GATEWAY = "https://gateway.invalid/v1?pool=blue%20team&pool=green"


def _reply(request: httpx2.Request) -> httpx2.Response:
    assert request.method == "POST"
    assert request.url.host == "gateway.invalid"
    assert request.url.raw_path == b"/v1/responses?pool=blue%20team&pool=green&lang=en"
    assert json.loads(request.content)["input"] == "demo"
    return httpx2.Response(
        200,
        json={
            "id": "r",
            "output": [
                {
                    "id": "m",
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "done", "annotations": []}],
                }
            ],
        },
    )


def test_gateway_query() -> None:
    calls: list[httpx2.Request] = []

    def send(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return _reply(request)

    with OpenAI(
        base_url=_GATEWAY,
        api_key="synthetic",
        http_client=httpx2.Client(transport=httpx2.MockTransport(send)),
        max_retries=0,
    ) as client:
        result = client.responses.create(model="demo", input="demo", extra_query={"lang": "en"})
        assert result.output_text == "done"
        with pytest.raises(ValueError, match="base_url") as exc:
            client.responses.create(model="demo", input="demo", extra_query={"pool": "other"})
        assert all(word not in str(exc.value) for word in ("green", "pool", "other", "synthetic"))
    assert len(calls) == 1


def test_conflict_before_http_client_defaults() -> None:
    def unexpected(_request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("Conflicting routes must stop before dispatch")

    with OpenAI(
        base_url=_GATEWAY,
        api_key="synthetic",
        http_client=httpx2.Client(transport=httpx2.MockTransport(unexpected), params={"lang": "en"}),
        max_retries=0,
    ) as client:
        with pytest.raises(ValueError, match="base_url"):
            client.get("/models?pool=red", cast_to=object)


def test_module_gateway_query(monkeypatch: pytest.MonkeyPatch) -> None:
    # The module can switch its base URL without going through the client's setter.
    with httpx2.Client(transport=httpx2.MockTransport(_reply)) as http:
        monkeypatch.setattr(openai, "_client", None)
        monkeypatch.setattr(openai, "api_key", "synthetic")
        monkeypatch.setattr(openai, "api_type", "openai")
        monkeypatch.setattr(openai, "http_client", http)
        monkeypatch.setattr(openai, "base_url", _GATEWAY)
        result = openai.responses.create(model="demo", input="demo", extra_query={"lang": "en"})
        assert result.output_text == "done"


@pytest.mark.asyncio
async def test_gateway_query_async() -> None:
    calls: list[httpx2.Request] = []

    async def send(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return _reply(request)

    async with AsyncOpenAI(
        base_url=_GATEWAY,
        api_key="synthetic",
        default_query={"lang": "en"},
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send)),
        max_retries=0,
    ) as client:
        result = await client.responses.create(model="demo", input="demo")
        assert result.output_text == "done"
        with pytest.raises(ValueError, match="base_url"):
            await client.get("/models?%70ool=other", cast_to=object)
    assert len(calls) == 1
