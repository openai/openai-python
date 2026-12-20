from __future__ import annotations

from unittest import mock

import httpx2
import pytest

from openai import OpenAI, AsyncOpenAI, APIStatusError


@pytest.mark.parametrize("async_mode", [False, True])
@pytest.mark.parametrize(
    "status,headers,delay",
    [
        (429, {"retry-after": "1e999"}, None),
        (503, {"retry-after": "9" * 400}, None),
        (429, {"retry-after-ms": "1e999"}, None),
        (503, {"retry-after-ms": "9" * 400}, None),
        (401, {"retry-after": "1e999", "x-should-retry": "true"}, None),
        (429, {"retry-after": "inf"}, 0.5),
        (503, {"retry-after": " +Infinity "}, 0.5),
        (429, {"retry-after": "NaN"}, 0.5),
        (429, {"retry-after": "-1e999"}, 0.5),
        (429, {"retry-after": "1_21"}, None),
        (503, {"retry-after": "Thu, 01 Jan 2026 00:02:01 GMT junk"}, None),
        (429, {"retry-after-ms": "1_0"}, 0.01),
        (429, {"retry-after-ms": "120_001", "retry-after": "2"}, None),
        (503, {"retry-after-ms": "1e9_99", "retry-after": "2"}, None),
        (429, {"retry-after-ms": "1e999", "retry-after": "2"}, None),
        (429, {"retry-after-ms": "inf", "retry-after": "90"}, 90.0),
        (503, {"retry-after-ms": "-1e999", "retry-after": "2"}, 2.0),
        (429, {"retry-after-ms": "NaN", "retry-after": "121", "x-should-retry": "true"}, None),
        (503, {"retry-after-ms": "NaN", "retry-after": "1_21"}, 0.5),
        (429, {"retry-after-ms": "NaN", "retry-after": "Thu, 01 Jan 2026 00:00:01 GMT"}, 1.0),
        (429, {"retry-after-ms": "NaN", "retry-after": "Thu, 01 Jan 2026 00:00:01 GMT junk"}, 0.5),
        (429, {"retry-after-ms": "1_0", "retry-after": "121"}, None),
        (503, {"retry-after-ms": "1_0", "retry-after": "0"}, 0.01),
        (503, {"retry-after-ms": "1_0", "retry-after": "Thu, 01 Jan 2026 00:00:00 GMT"}, 0.01),
        (429, {"retry-after-ms": "\u0661", "retry-after": "2"}, 2.0),
        (503, {"retry-after-ms": "-0e-400", "retry-after": "121"}, 0.5),
        (429, {"retry-after-ms": "-1.0e-400", "retry-after": "121"}, None),
        (429, {"retry-after-ms": "-1", "retry-after": "1"}, 1.0),
        (429, {"retry-after-ms": "-1", "retry-after": "121"}, None),
        (429, {"retry-after-ms": "-1", "retry-after": "1_21"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": "1_20"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": "1e9_99"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": "1e999"}, None),
        (429, {"retry-after-ms": "-1", "retry-after": "\u0661\u0662\u0661"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": "1e\u0669\u0669\u0669"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": "120\u00a0"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": "45\f"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": " \t1\t "}, 1.0),
        (429, {"retry-after-ms": "250", "retry-after": "120\u00a0"}, 0.25),
        (429, {"retry-after-ms": "-1", "retry-after": "Thu, 01 Jan 2026 00:00:01 GMT"}, 1.0),
        (429, {"retry-after-ms": "-1", "retry-after": "Thursday, 01-Jan-26 00:00:01 GMT"}, 1.0),
        (429, {"retry-after-ms": "-1", "retry-after": "Thu Jan  1 00:00:01 2026"}, 1.0),
        (429, {"retry-after-ms": "-1", "retry-after": "Thu Jan  1 00:00:01 2026 junk"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": "invalid"}, 0.5),
        (429, {"retry-after-ms": "-1", "retry-after": "Fri, 30 Feb 2999 00:00:00 GMT"}, 0.5),
        (429, {"retry-after-ms": "0", "retry-after": "1"}, 0.5),
        (429, {"retry-after": "1e2"}, 100.0),
        (503, {"retry-after-ms": "1e5"}, 100.0),
    ],
)
async def test_retry_after_numeric_overflow(
    async_mode: bool, status: int, headers: dict[str, str], delay: float | None
) -> None:
    attempts = 0
    body = {"message": "Synthetic retry error", "type": "synthetic_error", "code": "synthetic_code"}

    def handle(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        assert request.url.path == "/models/test"
        raw_headers = [(name.encode("ascii"), value.encode("utf-8")) for name, value in headers.items()]
        raw_headers.append((b"x-request-id", b"synthetic-id"))
        return httpx2.Response(status, headers=raw_headers, json={"error": body})

    with (
        mock.patch("time.time", return_value=1767225600),
        mock.patch("time.sleep") as sync_sleep,
        mock.patch("anyio.sleep") as async_sleep,
    ):
        with mock.patch("openai._base_client.random", return_value=0), pytest.raises(APIStatusError) as exc:
            if async_mode:
                async with AsyncOpenAI(
                    api_key="synthetic-key",
                    base_url="https://retry.test",
                    max_retries=1,
                    http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handle), trust_env=False),
                ) as async_client:
                    await async_client.models.retrieve("test")
            else:
                with OpenAI(
                    api_key="synthetic-key",
                    base_url="https://retry.test",
                    max_retries=1,
                    http_client=httpx2.Client(transport=httpx2.MockTransport(handle), trust_env=False),
                ) as client:
                    client.models.retrieve("test")

    assert attempts == (1 if delay is None else 2)
    assert (async_sleep if async_mode else sync_sleep).call_args_list == ([] if delay is None else [mock.call(delay)])
    assert exc.value.status_code == status
    assert exc.value.body == body
    assert exc.value.request_id == "synthetic-id"
    assert all(exc.value.response.headers[key] == value for key, value in headers.items())
