from __future__ import annotations

import json
import asyncio
import threading
from typing import Iterator, AsyncIterator
from contextlib import contextmanager
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

import httpx2
import pytest

from openai import APIError, AsyncOpenAI, AsyncStream, CallFinishedEvent
from examples.stream_outcomes import main, consume


@contextmanager
def server_for(
    events: list[dict[str, object]], *, stall: bool = False, tail: bytes = b""
) -> Iterator[tuple[str, list[int]]]:
    sends: list[int] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            sends.append(1)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            try:
                for event in events:
                    self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())
                    self.wfile.flush()
                self.wfile.write(tail)
                if stall:
                    self.connection.settimeout(6)
                    self.connection.recv(1)
            except (BrokenPipeError, ConnectionResetError):
                # A test can close the client stream before the server finishes writing.
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", sends
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize("kind", ["completed", "failed", "disconnect"])
async def test_program_exit_status(
    kind: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    events: list[dict[str, object]] = []
    if kind != "disconnect":
        events.append({"type": f"response.{kind}", "response": {"id": "resp_test", "status": kind, "output": []}})
    with server_for(events) as (url, sends):
        monkeypatch.setenv("OPENAI_API_KEY", "synthetic-key")
        monkeypatch.setenv("OPENAI_BASE_URL", url)
        monkeypatch.setenv("OPENAI_MODEL", "synthetic-model")
        if kind == "completed":
            await main()
        else:
            with pytest.raises(SystemExit) as exit_status:
                await main()
            assert exit_status.value.code == 1
    assert capsys.readouterr().out.strip() == kind
    assert sends == [1]


async def test_completion_must_match_the_created_response() -> None:
    events: list[dict[str, object]] = [
        {"type": "response.created", "response": {"id": "resp_first", "output": []}},
        {"type": "response.completed", "response": {"id": "resp_other", "output": []}},
    ]
    with server_for(events) as (url, sends):
        async with AsyncOpenAI(api_key="synthetic-key", base_url=url) as client:
            result = await consume(client, model="synthetic-model", stop=asyncio.Event())
    assert result.kind == "failed"
    assert sends == [1]


@pytest.mark.parametrize(
    "case",
    ["completed", "user_stop", "timeout", "disconnect", "partial_utf8", "nested_error", "top_level_error", "failed"],
)
async def test_stream_outcomes_send_once(
    case: str, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    code = "billing_not_active"
    events: list[dict[str, object]] = [{"type": "response.output_text.delta", "delta": "synthetic-private"}]
    if case == "completed":
        events.append(
            {"type": "response.completed", "response": {"id": "resp_test", "status": "completed", "output": []}}
        )
    elif case == "failed":
        events.append(
            {
                "type": "response.failed",
                "response": {
                    "id": "resp_test",
                    "status": "failed",
                    "output": [],
                    "error": {"code": code, "message": "synthetic-private"},
                },
            }
        )
    elif case == "nested_error":
        events.append({"error": {"code": code, "message": "synthetic-private", "type": "billing_error"}})
    elif case == "top_level_error":
        events.append({"type": "error", "code": code, "message": "synthetic-private", "param": None})
    stop = asyncio.Event()
    responses: list[httpx2.Response] = []

    async def on_response(response: httpx2.Response) -> None:
        responses.append(response)
        if case == "user_stop":
            asyncio.get_running_loop().call_later(0.02, stop.set)

    stall = case in {"timeout", "user_stop"}
    # A close-delimited stream can end two bytes into a three-byte character.
    tail = b'data: {"type":"response.output_text.delta","delta":"\xe2\x82' if case == "partial_utf8" else b""
    with server_for(events, stall=stall, tail=tail) as (url, sends):
        # A read timeout must not make a missed stop look successful.
        timeout = httpx2.Timeout(3, read=0.05 if case == "timeout" else None)
        async with AsyncOpenAI(
            api_key="synthetic-key",
            base_url=url,
            max_retries=2,
            timeout=timeout,
            http_client=httpx2.AsyncClient(timeout=timeout, trust_env=False, event_hooks={"response": [on_response]}),
        ) as client:
            # Cold event parsing can take longer than two seconds. For stalled streams
            # keep the guard shorter than the server wait so EOF cannot hide a missed stop.
            result = await asyncio.wait_for(
                consume(client, model="synthetic-model", stop=stop), timeout=2 if stall else 10
            )
        assert len(sends) == 1
        assert responses and all(response.is_closed for response in responses)
    expected = "failed" if case in {"nested_error", "top_level_error"} else case
    assert result.kind == ("disconnect" if case == "partial_utf8" else expected)
    assert result.code == (code if case in {"nested_error", "top_level_error", "failed"} else None)
    captured = capsys.readouterr()
    assert "synthetic-private" not in captured.out + captured.err + caplog.text


@pytest.mark.parametrize(
    "response, kind, code",
    [
        ({"id": "resp_test", "output": []}, "completed", None),
        ({}, "failed", None),
        ({"id": "", "output": []}, "failed", None),
        ({"id": " ", "output": []}, "failed", None),
        ({"id": 1, "output": []}, "failed", None),
        ({"id": "resp_test"}, "failed", None),
        ({"id": "resp_test", "output": None}, "failed", None),
        ({"id": "resp_test", "output": {}}, "failed", None),
        (
            {"id": "resp_test", "output": [], "status": "failed", "error": {"code": "billing_not_active"}},
            "failed",
            "billing_not_active",
        ),
        ({"status": "completed", "error": {"code": "billing_not_active"}}, "failed", "billing_not_active"),
        ({"id": "resp_test", "output": [], "status": "failed"}, "failed", None),
        ({"id": "resp_test", "output": [], "status": "incomplete"}, "failed", None),
        (
            {
                "id": "resp_test",
                "output": [],
                "status": "completed",
                "incomplete_details": {"reason": "max_output_tokens"},
            },
            "failed",
            None,
        ),
        (None, "failed", None),
    ],
)
async def test_completed_event_cannot_hide_failure(response: object, kind: str, code: str | None) -> None:
    sends = 0

    def send(_: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        event = {"type": "response.completed", "response": response}
        return httpx2.Response(
            200, headers={"content-type": "text/event-stream"}, content=f"data: {json.dumps(event)}\n\n"
        )

    async with AsyncOpenAI(
        api_key="synthetic-key", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send))
    ) as client:
        result = await consume(client, model="synthetic", stop=asyncio.Event())
    assert sends == 1
    assert (result.kind, result.code) == (kind, code)


async def test_invalid_utf8_is_not_a_disconnect() -> None:
    with server_for([], tail=b"data: \xff\n\n") as (url, sends):
        async with AsyncOpenAI(
            api_key="synthetic-key",
            base_url=url,
            http_client=httpx2.AsyncClient(trust_env=False),
        ) as client:
            with pytest.raises(UnicodeDecodeError):
                await consume(client, model="synthetic-model", stop=asyncio.Event())
        assert len(sends) == 1


@pytest.mark.parametrize("phase", ["before_headers", "before_event", "after_event"])
@pytest.mark.parametrize("reason", ["user_stop", "timeout", "caller_cancel"])
async def test_idle_transport_closes_at_each_phase(phase: str, reason: str, monkeypatch: pytest.MonkeyPatch) -> None:
    ready = threading.Event()
    closed = threading.Event()
    handed_off = asyncio.Event()
    consumed = asyncio.Event()
    original_enter = AsyncStream.__aenter__
    original_iter = AsyncStream.__aiter__

    async def observe_enter(stream: AsyncStream[object]) -> AsyncStream[object]:
        result = await original_enter(stream)
        handed_off.set()
        return result

    async def observe_iteration(stream: AsyncStream[object]) -> AsyncIterator[object]:
        async for event in original_iter(stream):
            yield event
            # The consumer has handled this event and requested the next one.
            consumed.set()

    monkeypatch.setattr(AsyncStream, "__aenter__", observe_enter)
    monkeypatch.setattr(AsyncStream, "__aiter__", observe_iteration)
    sends: list[int] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            sends.append(1)
            if phase != "before_headers":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                if phase == "after_event":
                    self.wfile.write(b'data: {"type":"response.output_text.delta","delta":"private"}\n\n')
                    self.wfile.flush()
            ready.set()
            self.connection.settimeout(6)
            if self.connection.recv(1) == b"":
                closed.set()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        stop = asyncio.Event()
        timeout = httpx2.Timeout(3, read=0.5 if reason == "timeout" else None)
        async with AsyncOpenAI(
            api_key="synthetic-key",
            max_retries=0,
            timeout=timeout,
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            http_client=httpx2.AsyncClient(timeout=timeout, trust_env=False),
        ) as client:
            task = asyncio.create_task(consume(client, model="synthetic-model", stop=stop))
            assert await asyncio.to_thread(ready.wait, 3)
            if phase == "before_event":
                await asyncio.wait_for(handed_off.wait(), 3)
                assert not consumed.is_set()
            elif phase == "after_event":
                await asyncio.wait_for(consumed.wait(), 3)
                assert handed_off.is_set()
            else:
                assert not handed_off.is_set()
            if reason == "user_stop":
                stop.set()
            elif reason == "caller_cancel":
                task.cancel()
            if reason == "caller_cancel":
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(task, timeout=2)
            else:
                assert (await asyncio.wait_for(task, timeout=2)).kind == reason
            assert await asyncio.to_thread(closed.wait, 1)
            assert sends == [1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize("case", ["timeout", "disconnect", "rejected"])
async def test_stream_open_failure_never_replays(case: str) -> None:
    sends = 0
    finished: list[CallFinishedEvent] = []

    def send(request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if case == "timeout":
            raise httpx2.ReadTimeout("synthetic", request=request)
        if case == "disconnect":
            raise httpx2.ReadError("synthetic", request=request)
        return httpx2.Response(
            429,
            headers={"retry-after-ms": "1", "x-request-id": "req_synthetic"},
            json={"error": {"code": "rate_limit_exceeded", "message": "synthetic"}},
        )

    async with AsyncOpenAI(
        api_key="synthetic-key",
        on_call_finished=finished.append,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send)),
    ) as client:
        result = await consume(client, model="synthetic-model", stop=asyncio.Event())
    assert sends == 1
    assert result.kind == ("failed" if case == "rejected" else case)
    assert result.code == ("rate_limit_exceeded" if case == "rejected" else None)
    assert [(e.attempts_sent, e.retries_sent, e.outcome) for e in finished] == [(1, 0, "error")]


async def test_stop_before_scheduled_reader_starts() -> None:
    stop = asyncio.Event()
    sends = 0
    finished: list[CallFinishedEvent] = []

    def send(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=b"data: [DONE]\n\n")

    async with AsyncOpenAI(
        api_key="synthetic-key",
        on_call_finished=finished.append,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send)),
    ) as client:
        asyncio.get_running_loop().call_soon(stop.set)
        result = await consume(client, model="synthetic-model", stop=stop)
    assert sends == 0
    assert finished == []
    assert result.kind == "user_stop"


@pytest.mark.parametrize("ending", ["eof", "read_error", "timeout", "completed", "failed", "nested_error"])
async def test_stop_competes_with_stream_ending(ending: str) -> None:
    stop = asyncio.Event()
    finished: list[CallFinishedEvent] = []
    closed = False

    class Feed(httpx2.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b'data: {"type":"response.output_text.delta","delta":"hello"}\n\n'
            if ending == "nested_error":
                yield b'data: {"error":{"code":"billing_not_active","message":"synthetic","type":"billing_error"}}\n\n'
            stop.set()
            if ending == "read_error":
                raise httpx2.ReadError("synthetic")
            if ending == "timeout":
                raise httpx2.ReadTimeout("synthetic")
            if ending == "completed":
                yield b'data: {"type":"response.completed","response":{"id":"resp_test","status":"completed","output":[]}}\n\n'
            if ending == "failed":
                yield b'data: {"type":"response.failed","response":{"error":{"code":"billing_not_active"}}}\n\n'

        async def aclose(self) -> None:
            nonlocal closed
            stop.set()
            await asyncio.sleep(0.01)
            closed = True

    def send(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=Feed())

    async with AsyncOpenAI(
        api_key="synthetic-key",
        on_call_finished=finished.append,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send)),
    ) as client:
        result = await consume(client, model="synthetic-model", stop=stop)
    if ending in {"failed", "nested_error"}:
        assert (result.kind, result.code) == ("failed", "billing_not_active")
    else:
        assert (result.kind, result.code) == ("completed" if ending == "completed" else "user_stop", None)
    assert closed
    assert [(e.status_code, e.outcome, e.attempts_sent) for e in finished] == [(200, "success", 1)]


@pytest.mark.parametrize(
    "status, closing",
    [
        ("completed", "slow"),
        ("failed", "slow"),
        ("completed", "error"),
        ("failed", "error"),
        ("nested_error", "error"),
        ("nested_error", "wrapped"),
        ("completed", "socket"),
        ("failed", "socket"),
        ("nested_error", "socket"),
        ("eof", "socket"),
        ("eof", "timeout"),
        ("unrelated_error", "error"),
    ],
)
@pytest.mark.parametrize("request_stop", [True, False], ids=["stop", "no-stop"])
async def test_stop_during_close_preserves_terminal_result(status: str, closing: str, request_stop: bool) -> None:
    stop = asyncio.Event()
    close_finished = False

    class Feed(httpx2.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            if status in ("eof", "unrelated_error"):
                return
            if status == "nested_error":
                yield b'data: {"error":{"code":"billing_not_active","message":"synthetic","type":"billing_error"}}\n\n'
                return
            payload = {"type": f"response.{status}", "response": {"id": "resp_test", "status": status, "output": []}}
            yield f"data: {json.dumps(payload)}\n\n".encode()

        async def aclose(self) -> None:
            nonlocal close_finished
            if request_stop:
                stop.set()
            if closing == "socket":
                raise OSError("synthetic socket failure")
            if closing == "timeout":
                raise TimeoutError("synthetic close timeout")
            if closing == "wrapped":
                try:
                    raise OSError("synthetic socket failure")
                except OSError as exc:
                    raise httpx2.CloseError("synthetic close failure") from exc
            if closing == "error":
                if status == "unrelated_error":
                    try:
                        raise APIError(
                            "other call",
                            httpx2.Request("GET", "https://example.invalid"),
                            body={"code": "billing_not_active"},
                        )
                    except APIError as prior:
                        raise httpx2.ReadTimeout("synthetic close timeout") from prior
                raise httpx2.ReadError("synthetic close error")
            await asyncio.sleep(0.01)
            close_finished = True

    def send(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=Feed())

    async with AsyncOpenAI(
        api_key="synthetic-key", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send))
    ) as client:
        result = await consume(client, model="synthetic-model", stop=stop)
    if status == "nested_error":
        assert (result.kind, result.code) == ("failed", "billing_not_active")
    elif status in ("eof", "unrelated_error"):
        interrupted = "disconnect" if closing == "socket" else "timeout"
        assert (result.kind, result.code) == ("user_stop" if request_stop else interrupted, None)
    else:
        assert result.kind == status
    assert close_finished is (closing == "slow")


async def test_key_error_before_stream_is_not_a_disconnect() -> None:
    async def key() -> str:
        raise OSError("synthetic key store failure")

    def send(_: httpx2.Request) -> httpx2.Response:
        pytest.fail("A missing key must prevent dispatch")

    async with AsyncOpenAI(api_key=key, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send))) as client:
        with pytest.raises(OSError, match="synthetic key store failure"):
            await consume(client, model="synthetic", stop=asyncio.Event())


@pytest.mark.parametrize("failure", ["cancel", "value", "timeout", "eof"])
async def test_close_error_after_read_failure(failure: str) -> None:
    class Feed(httpx2.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            yield b'data: {"type":"response.output_text.delta","delta":"hello"}\n\n'
            if failure == "cancel":
                reader = asyncio.current_task()
                assert reader is not None
                reader.cancel()
                await asyncio.sleep(0)
            if failure == "value":
                raise ValueError("reader failure")
            if failure == "timeout":
                raise httpx2.ReadTimeout("reader timeout")

        async def aclose(self) -> None:
            raise OSError("synthetic close failure")

    def send(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, stream=Feed())

    async with AsyncOpenAI(
        api_key="synthetic-key", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(send))
    ) as client:
        try:
            raise ValueError("unrelated caller failure")
        except ValueError:
            reading = consume(client, model="synthetic", stop=asyncio.Event())
            if failure == "cancel":
                with pytest.raises(asyncio.CancelledError):
                    await reading
            elif failure == "value":
                with pytest.raises(ValueError, match="reader failure"):
                    await reading
            else:
                result = await reading
                assert result.kind == ("timeout" if failure == "timeout" else "disconnect")
