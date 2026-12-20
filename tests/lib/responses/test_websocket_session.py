from __future__ import annotations

import io
import json
import asyncio
import threading
from typing import Any, Callable, Generator, AsyncGenerator
from pathlib import Path
from contextlib import contextmanager, asynccontextmanager
from dataclasses import replace

import anyio
import httpx2
import pytest
from websockets.exceptions import ConnectionClosedOK, ConnectionClosedError
from websockets.sync.server import ServerConnection, serve

from openai import OpenAI, AsyncOpenAI, omit
from openai._types import Headers
from openai.lib.responses_websocket import (
    ResponsesWebSocketError,
    ResponsesWebSocketLimits,
    ResponsesWebSocketSession,
    ResponsesWebSocketBufferError,
    AsyncResponsesWebSocketSession,
)
from openai.types.websocket_reconnection import ReconnectingEvent, ReconnectingOverrides
from openai.types.responses.responses_server_event import ResponseWsError

from .test_websocket_contract import SCENARIOS, scenario_server

LIMITS = ResponsesWebSocketLimits(
    max_lanes=8,
    max_events_per_lane=32,
    max_events=64,
    max_bytes_per_lane=256_000,
    max_bytes=512_000,
    max_response_bytes=512_000,
)


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("beta", [False, True])
async def test_raw_receive_preserves_text_utf8_and_binary_bytes(mode: str, beta: bool) -> None:
    text_message = ' { "type": "response.future", "text": "東京🙂" }\n'
    binary_message = b"\x00\xff\x80"

    def script(socket: ServerConnection) -> None:
        for message in [text_message, binary_message]:
            socket.send(message)

    with script_server(script) as url:
        if mode == "sync":
            with OpenAI(api_key="fake-raw-key", base_url=url, http_client=httpx2.Client(trust_env=False)) as client:
                resource = client.beta.responses if beta else client.responses
                with resource.connect() as connection:
                    assert connection.recv_bytes() == text_message.encode("utf-8")
                    assert connection.recv_bytes() == binary_message
        else:
            async with AsyncOpenAI(
                api_key="fake-raw-key", base_url=url, http_client=httpx2.AsyncClient(trust_env=False)
            ) as async_client:
                async_resource = async_client.beta.responses if beta else async_client.responses
                async with async_resource.connect() as async_connection:
                    assert await async_connection.recv_bytes() == text_message.encode("utf-8")
                    assert await async_connection.recv_bytes() == binary_message


@pytest.fixture(autouse=True)
def bypass_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")


class Driver:
    def __init__(self, session: Any, mode: str) -> None:
        self.session = session
        self.mode = mode

    async def call(self, lane: Any, method: str, *args: Any, **kwargs: Any) -> Any:
        if self.mode == "async":
            return await asyncio.wait_for(getattr(lane, method)(*args, **kwargs), timeout=5)
        if method in {"recv", "get_final_response"}:
            kwargs.setdefault("timeout", 5)
        return await asyncio.to_thread(getattr(lane, method), *args, **kwargs)


@asynccontextmanager
async def session_for(
    mode: str,
    url: str,
    limits: ResponsesWebSocketLimits = LIMITS,
    connection_options: dict[str, Any] | None = None,
    client_headers: dict[str, str] | None = None,
    connection_headers: Headers | None = None,
    session_options: dict[str, Any] | None = None,
) -> AsyncGenerator[Driver]:
    options = connection_options or {}
    headers = {"X-Contract-Test": "synthetic", **(connection_headers or {})}
    if mode == "sync":
        with (
            OpenAI(
                api_key="fake-contract-key",
                base_url=url,
                default_headers=client_headers,
                http_client=httpx2.Client(trust_env=False),
            ) as client,
            client.responses.connect(extra_query={"contract": "1"}, extra_headers=headers, **options) as connection,
            ResponsesWebSocketSession(connection, limits=limits, **(session_options or {})) as session,
        ):
            yield Driver(session, mode)
    else:
        async with (
            AsyncOpenAI(
                api_key="fake-contract-key",
                base_url=url,
                default_headers=client_headers,
                http_client=httpx2.AsyncClient(trust_env=False),
            ) as async_client,
            async_client.responses.connect(
                extra_query={"contract": "1"}, extra_headers=headers, **options
            ) as async_connection,
            AsyncResponsesWebSocketSession(async_connection, limits=limits, **(session_options or {})) as async_session,
        ):
            yield Driver(async_session, mode)


@contextmanager
def script_server(
    script: Callable[[ServerConnection], None], *, expected_connections: int = 1
) -> Generator[str, None, None]:
    failures: list[Exception] = []
    sockets: list[ServerConnection] = []
    finished: list[threading.Event] = []

    def handle(socket: ServerConnection) -> None:
        sockets.append(socket)
        done = threading.Event()
        finished.append(done)
        try:
            script(socket)
            if socket.protocol.close_code is None:
                with pytest.raises(ConnectionClosedOK):
                    socket.recv(timeout=5)
        except Exception as exc:
            failures.append(exc)
        finally:
            socket.close()
            done.set()

    with serve(handle, "127.0.0.1", 0, close_timeout=1) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.socket.getsockname()[1]}/v1"
        finally:
            for socket in sockets:
                socket.close()
            server.shutdown()
            thread.join(timeout=5)
            assert not thread.is_alive()
            for done in finished:
                assert done.wait(5)
            assert len(sockets) == expected_connections
            assert not failures, failures


def response_event(kind: str, lane: str | None = None, **response_fields: Any) -> dict[str, Any]:
    response: dict[str, Any] = {
        "id": f"resp_{lane or 'default'}",
        "object": "response",
        "created_at": 1,
        "model": "gpt-4o-mini",
        "output": [],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "status": "in_progress" if kind == "created" else kind,
        **response_fields,
    }
    return {
        "type": f"response.{kind}",
        "sequence_number": 1,
        "response": response,
        **({"stream_id": lane} if lane else {}),
    }


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("stream_id", [None, "voice"])
async def test_invalid_buffer_reference_leaves_lane_reusable(mode: str, stream_id: str | None) -> None:
    def script(socket: ServerConnection) -> None:
        for prompt in ("first", "retry"):
            command = json.loads(socket.recv(timeout=5))
            assert command["input"] == prompt
            assert command.get("stream_id") == stream_id
            socket.send(json.dumps(response_event("completed", stream_id, id=f"resp_{prompt}")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default if stream_id is None else driver.session.lane(stream_id)
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_first"
            for fields in ({}, {"buffer_id": None}, {"buffer_id": ""}, {"buffer_id": 42}):
                ref = {"type": "content_part_buffer_reference", **fields}
                with pytest.raises(ValueError, match="buffer_id"):
                    await driver.call(
                        lane, "send", {"type": "response.create", "input": [{"role": "user", "content": [ref]}]}
                    )
            assert (await driver.call(lane, "get_final_response")).id == "resp_first"
            await driver.call(lane, "send", {"type": "response.create", "input": "retry"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_retry"


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_buffer_commands_and_acknowledgments_use_the_named_lane(mode: str) -> None:
    audio = {"type": "input_audio", "format": {"type": "audio/wav"}}
    commands = [
        (
            {"type": "content_part_buffer.create", "content": audio},
            {"type": "content_part_buffer.created", "content": audio, "expires_at": 123},
        ),
        (
            {"type": "content_part_buffer.append", "data": "AA=="},
            {"type": "content_part_buffer.appended", "expires_at": 123},
        ),
        ({"type": "content_part_buffer.delete"}, {"type": "content_part_buffer.deleted"}),
    ]

    def script(socket: ServerConnection) -> None:
        for command, ack in commands:
            assert json.loads(socket.recv()) == {**command, "buffer_id": "b", "stream_id": "voice"}
            socket.send(json.dumps({**ack, "buffer_id": "b", "stream_id": "voice"}))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.lane("voice")
            for command, ack in commands:
                event = {**command, "buffer_id": "b"}
                with pytest.raises(ValueError, match="stream_id"):
                    await driver.call(lane, "send", {**event, "stream_id": "other"})
                await driver.call(lane, "send", event)
                assert "stream_id" not in event
                received = await driver.call(lane, "recv")
                assert (received.type, received.stream_id) == (ack["type"], "voice")


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("reference", [None, "other", "expired"])
@pytest.mark.parametrize("include_id", [False, True])
async def test_buffer_error_before_response_created_keeps_the_pending_lane(
    mode: str, reference: str | None, include_id: bool
) -> None:
    send_created = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "content_part_buffer.delete"
        assert json.loads(socket.recv())["type"] == "response.create"
        socket.send(
            json.dumps(
                {
                    "type": "error",
                    "stream_id": "voice",
                    "error": {
                        "type": "invalid_request_error",
                        "code": "buffer_not_found",
                        "message": "missing",
                        "param": "buffer_id",
                        **({"details": {"buffer_id": "expired"}} if include_id else {}),
                    },
                }
            )
        )
        assert send_created.wait(5)
        socket.send(json.dumps(response_event("created", "voice")))
        socket.send(json.dumps(response_event("completed", "voice")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.lane("voice")
            await driver.call(lane, "send", {"type": "content_part_buffer.delete", "buffer_id": "expired"})
            part = {"type": "content_part_buffer_reference", "buffer_id": reference}
            data = "text" if reference is None else [{"role": "user", "content": [part]}]
            await driver.call(lane, "send", {"type": "response.create", "input": data})
            error = (await driver.call(lane, "recv")).error
            assert error.code == "buffer_not_found"
            assert getattr(error.details, "buffer_id", None) == ("expired" if include_id else None)
            try:
                with pytest.raises(RuntimeError, match="Consume the current response"):
                    await driver.call(lane, "send", {"type": "response.create", "input": "second"})
            finally:
                send_created.set()
            assert (await driver.call(lane, "get_final_response")).id == "resp_voice"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("control_reply", ["ack", "error", "reconnect"])
async def test_buffer_command_cannot_hide_a_subsequent_create_rejection(mode: str, control_reply: str) -> None:
    error = {
        "type": "error",
        "stream_id": "voice",
        "error": {
            "type": "invalid_request_error",
            "message": "missing",
            "code": "buffer_not_found",
            "param": "buffer_id",
        },
    }

    def recover(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") == "fresh":
            socket.send(json.dumps({"type": "response.future", "stream_id": "voice", "ready": True}))
        else:
            assert json.loads(socket.recv())["type"] == "content_part_buffer.delete"
            if control_reply == "reconnect":
                socket.close(code=1011)
                return
        assert json.loads(socket.recv())["type"] == "response.create"
        if control_reply == "ack":
            socket.send(json.dumps({"type": "content_part_buffer.deleted", "stream_id": "voice", "buffer_id": "b"}))
        elif control_reply == "error":
            socket.send(json.dumps(error))
        socket.send(json.dumps(error))
        assert json.loads(socket.recv(timeout=5))["input"] == "retry"
        socket.send(json.dumps(response_event("completed", "voice")))

    with script_server(script, expected_connections=2 if control_reply == "reconnect" else 1) as url:
        async with session_for(
            mode, url, connection_options={"on_reconnecting": recover, "initial_delay": 0, "max_retries": 1}
        ) as driver:
            lane = driver.session.lane("voice")
            await driver.call(lane, "send", {"type": "content_part_buffer.delete", "buffer_id": "b"})
            if control_reply == "reconnect":
                assert (await driver.call(lane, "recv")).ready
            ref = {"type": "content_part_buffer_reference", "buffer_id": "b"}
            await driver.call(lane, "send", {"type": "response.create", "input": [{"role": "user", "content": [ref]}]})
            if control_reply != "reconnect":
                reply = await driver.call(lane, "recv")
                assert reply.type == ("content_part_buffer.deleted" if control_reply == "ack" else "error")
            rejection = await driver.call(lane, "recv")
            with pytest.raises(ResponsesWebSocketError) as raised:
                await driver.call(lane, "get_final_response")
            assert raised.value.event is rejection
            await driver.call(lane, "send", {"type": "response.create", "input": "retry"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_voice"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("completed_first", [False, True])
@pytest.mark.parametrize(
    ("param", "details"),
    [
        ("buffer_id", {"buffer_id": "missing"}),
        ("buffer_id", {}),
        ("buffer_id", None),
        ("data", {"expires_at": 123}),
        ("data", None),
        (None, None),
    ],
)
async def test_buffer_error_preserves_the_lane_response(
    mode: str, completed_first: bool, param: str | None, details: dict[str, str | int] | None
) -> None:
    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.create"
        socket.send(json.dumps(response_event("created", "voice")))
        assert json.loads(socket.recv())["type"] == "content_part_buffer.append"
        error = {
            "type": "error",
            "stream_id": "voice",
            "error": {
                "type": "invalid_request_error",
                "code": "buffer_not_found" if param == "buffer_id" else "invalid_value",
                "message": "invalid buffer",
                **({"param": param} if param else {}),
                **({"details": details} if details is not None else {}),
            },
        }
        completed = response_event("completed", "voice")
        for event in (completed, error) if completed_first else (error, completed):
            socket.send(json.dumps(event))

        # A new create that references the missing buffer must still fail.
        assert json.loads(socket.recv())["type"] == "response.create"
        if param != "buffer_id":
            error["error"] = {"type": "invalid_request_error", "message": "missing", "code": "buffer_not_found"}
        socket.send(json.dumps(error))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.lane("voice")
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            assert (await driver.call(lane, "recv")).type == "response.created"
            append = {
                "type": "content_part_buffer.append",
                "buffer_id": "missing",
                "stream_id": "voice",
                "data": "AA==",
            }
            await driver.call(lane, "send", append)
            if completed_first:
                assert (await driver.call(lane, "recv")).type == "response.completed"
            error = (await driver.call(lane, "recv")).error
            assert error.param == param
            assert getattr(error.details, "buffer_id", None) == (details or {}).get("buffer_id")
            assert getattr(error.details, "expires_at", None) == (details or {}).get("expires_at")
            if not completed_first:
                with pytest.raises(RuntimeError, match="Consume the current response"):
                    await driver.call(lane, "send", {"type": "response.create", "input": "second"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_voice"

            ref = {"type": "content_part_buffer_reference", "buffer_id": "missing"}
            await driver.call(lane, "send", {"type": "response.create", "input": [{"role": "user", "content": [ref]}]})
            rejection = await driver.call(lane, "recv")
            assert rejection.error.code == "buffer_not_found"
            with pytest.raises(ResponsesWebSocketError) as raised:
                await driver.call(lane, "get_final_response")
            assert raised.value.event is rejection


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_later_buffer_error_preserves_the_create_rejection(mode: str) -> None:
    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.create"
        assert json.loads(socket.recv())["type"] == "content_part_buffer.delete"
        for param in ("previous_response_id", "buffer_id"):
            socket.send(
                json.dumps(
                    {
                        "type": "error",
                        "stream_id": "voice",
                        "error": {"type": "invalid_request_error", "message": "missing", "param": param},
                    }
                )
            )
        assert json.loads(socket.recv())["input"] == "retry"
        socket.send(json.dumps(response_event("completed", "voice")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.lane("voice")
            await driver.call(lane, "send", {"type": "response.create", "previous_response_id": "missing"})
            await driver.call(lane, "send", {"type": "content_part_buffer.delete", "buffer_id": "missing"})
            rejection = await driver.call(lane, "recv")
            assert rejection.error.param == "previous_response_id"
            assert (await driver.call(lane, "recv")).error.param == "buffer_id"
            with pytest.raises(ResponsesWebSocketError) as raised:
                await driver.call(lane, "get_final_response")
            assert raised.value.event is rejection
            await driver.call(lane, "send", {"type": "response.create", "input": "retry"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_voice"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("param", ["previous_response_id", "input", None])
async def test_buffer_command_cannot_hide_a_steering_error(mode: str, param: str | None) -> None:
    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.create"
        socket.send(json.dumps(response_event("created")))
        assert json.loads(socket.recv())["type"] == "response.steer"
        assert json.loads(socket.recv())["type"] == "content_part_buffer.delete"
        socket.send(
            json.dumps(
                {
                    "type": "error",
                    "error": {
                        "type": "invalid_request_error",
                        "message": "bad steer",
                        "code": "bad_command",
                        "param": param,
                    },
                }
            )
        )
        socket.send(json.dumps({"type": "content_part_buffer.deleted", "buffer_id": "clip"}))
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            assert (await driver.call(lane, "recv")).type == "response.created"
            await driver.call(
                driver.session.lane("other"),
                "send",
                {"type": "response.steer", "previous_response_id": "missing", "input": "change"},
            )
            await driver.call(lane, "send", {"type": "content_part_buffer.delete", "buffer_id": "clip"})
            with pytest.raises(ResponsesWebSocketError) as raised:
                await driver.call(lane, "get_final_response")
            assert isinstance(raised.value.event, ResponseWsError)
            assert raised.value.event.error.code == "bad_command"
            assert (await driver.call(lane, "recv")).type == "content_part_buffer.deleted"
            assert (await driver.call(lane, "recv")).type == "response.completed"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("delayed_reply", [False, True])
async def test_empty_buffer_details_preserve_response_with_pending_steer(mode: str, delayed_reply: bool) -> None:
    allow_reply = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.create"
        socket.send(json.dumps(response_event("created")))
        assert json.loads(socket.recv())["type"] == "content_part_buffer.append"
        assert json.loads(socket.recv())["type"] == "response.steer"
        error = {"type": "invalid_request_error", "code": "invalid_value", "message": "invalid audio", "details": {}}
        socket.send(json.dumps({"type": "error", "error": error}))
        if delayed_reply:
            socket.send(json.dumps(response_event("completed")))
            assert allow_reply.wait(timeout=5)
        steer = {"previous_response_id": "resp_default", "id": "steer_1"}
        socket.send(json.dumps({"type": "response.steer.accepted", "sequence_number": 2, "steer": steer}))
        if not delayed_reply:
            socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            assert (await driver.call(lane, "recv")).type == "response.created"
            await driver.call(lane, "send", {"type": "content_part_buffer.append", "buffer_id": "b", "data": "AA=="})
            await driver.call(
                lane, "send", {"type": "response.steer", "previous_response_id": "resp_default", "input": "change"}
            )
            try:
                assert (await driver.call(lane, "recv")).error.code == "invalid_value"
                if delayed_reply:
                    assert (await driver.call(lane, "get_final_response")).id == "resp_default"
            finally:
                allow_reply.set()
            assert (await driver.call(lane, "recv")).type == "response.steer.accepted"
            assert (await driver.call(lane, "get_final_response")).id == "resp_default"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("reply", ["accepted", "failed"])
async def test_answered_steer_does_not_claim_a_later_append_error(mode: str, reply: str) -> None:
    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.create"
        socket.send(json.dumps(response_event("created")))
        assert json.loads(socket.recv())["type"] == "response.steer"
        event: dict[str, Any] = {
            "type": "response.steer." + reply,
            "sequence_number": 2,
            "steer": {"previous_response_id": "resp_default"},
        }
        if reply == "accepted":
            event["steer"]["id"] = "steer_1"
        else:
            event["steer"]["input"] = "change"
            event["error"] = {"type": "invalid_request_error", "code": "invalid_input", "message": "bad steer"}
        socket.send(json.dumps(event))
        assert json.loads(socket.recv())["type"] == "content_part_buffer.append"
        error = {"type": "invalid_request_error", "code": "invalid_value", "message": "invalid audio"}
        socket.send(json.dumps({"type": "error", "error": error}))
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            assert (await driver.call(lane, "recv")).type == "response.created"
            await driver.call(
                driver.session.lane("other"),
                "send",
                {"type": "response.steer", "previous_response_id": "resp_default", "input": "change"},
            )
            assert (await driver.call(lane, "recv")).type == "response.steer." + reply
            await driver.call(lane, "send", {"type": "content_part_buffer.append", "buffer_id": "b", "data": "AA=="})
            assert (await driver.call(lane, "recv")).error.code == "invalid_value"
            with pytest.raises(RuntimeError, match="current response"):
                await driver.call(lane, "send", {"type": "response.create", "input": "too early"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_default"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("param", ["previous_response_id", "input", "input[0].content", "type", None])
async def test_plain_steer_rejection_does_not_claim_a_later_append_error(mode: str, param: str | None) -> None:
    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.steer"
        rejection = {"type": "invalid_request_error", "code": "bad_command", "message": "bad steer", "param": param}
        socket.send(json.dumps({"type": "error", "error": rejection}))
        assert json.loads(socket.recv())["type"] == "response.create"
        socket.send(json.dumps(response_event("created")))
        assert json.loads(socket.recv())["type"] == "content_part_buffer.append"
        error = {"type": "invalid_request_error", "code": "invalid_value", "message": "invalid audio"}
        socket.send(json.dumps({"type": "error", "error": error}))
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            await driver.call(
                driver.session.lane("other"),
                "send",
                {
                    "type": "response.steer",
                    "previous_response_id": "missing",
                    "input": [] if param == "input" else "change",
                },
            )
            assert (await driver.call(lane, "recv")).error.code == "bad_command"
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            assert (await driver.call(lane, "recv")).type == "response.created"
            await driver.call(lane, "send", {"type": "content_part_buffer.append", "buffer_id": "b", "data": "AA=="})
            assert (await driver.call(lane, "recv")).error.code == "invalid_value"
            with pytest.raises(RuntimeError, match="current response"):
                await driver.call(lane, "send", {"type": "response.create", "input": "too early"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_default"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize(
    "reply", ["response.steer.failed", "response.steer.accepted", "content_part_buffer.appended", "error"]
)
async def test_ambiguous_control_error_cannot_hide_a_later_create_rejection(mode: str, reply: str) -> None:
    allow_reply = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "content_part_buffer.append"
        assert json.loads(socket.recv())["type"] == "response.steer"
        error = {"type": "invalid_request_error", "code": "invalid_value", "message": "invalid command"}
        socket.send(json.dumps({"type": "error", "error": error}))
        assert allow_reply.wait(timeout=5)
        event: dict[str, Any] = {"type": reply}
        if reply.startswith("response.steer."):
            event.update(sequence_number=1, steer={"previous_response_id": "resp_parent"})
            if reply == "response.steer.failed":
                event["steer"]["input"] = "change"
                event["error"] = error
            else:
                event["steer"]["id"] = "steer_1"
        elif reply == "error":
            event["error"] = error
        else:
            event.update(buffer_id="b", expires_at=123)
        socket.send(json.dumps(event))
        assert json.loads(socket.recv(timeout=5))["type"] == "response.create"
        missing = {"type": "invalid_request_error", "code": "buffer_not_found", "message": "missing"}
        socket.send(json.dumps({"type": "error", "error": missing}))
        assert json.loads(socket.recv(timeout=5))["input"] == "retry"
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            await driver.call(lane, "send", {"type": "content_part_buffer.append", "buffer_id": "b", "data": "AA=="})
            await driver.call(
                lane, "send", {"type": "response.steer", "previous_response_id": "resp_parent", "input": "change"}
            )
            assert (await driver.call(lane, "recv")).error.code == "invalid_value"
            try:
                with pytest.raises(RuntimeError, match="remaining buffer and steering replies"):
                    await driver.call(lane, "send", {"type": "response.create", "input": "too early"})
            finally:
                allow_reply.set()
            assert (await driver.call(lane, "recv")).type == reply
            ref = {"type": "content_part_buffer_reference", "buffer_id": "missing"}
            await driver.call(lane, "send", {"type": "response.create", "input": [{"role": "user", "content": [ref]}]})
            rejection = await driver.call(lane, "recv")
            assert rejection.error.code == "buffer_not_found"
            with pytest.raises(ResponsesWebSocketError) as raised:
                await driver.call(lane, "get_final_response")
            assert raised.value.event is rejection
            await driver.call(lane, "send", {"type": "response.create", "input": "retry"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_default"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("queued", [False, True])
@pytest.mark.parametrize("reply", ["response.steer.failed", "response.steer.accepted", "content_part_buffer.appended"])
@pytest.mark.parametrize("consume_terminal", [False, True])
@pytest.mark.parametrize("prior_rejection", [False, True])
async def test_ambiguous_control_error_during_active_response(
    mode: str, queued: bool, reply: str, consume_terminal: bool, prior_rejection: bool
) -> None:
    allow_reply = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.create"
        socket.send(json.dumps(response_event("created")))
        if prior_rejection:
            assert json.loads(socket.recv())["previous_response_id"] == "missing"
            missing = {
                "type": "invalid_request_error",
                "code": "bad_command",
                "message": "missing",
                "param": "previous_response_id",
            }
            socket.send(json.dumps({"type": "error", "error": missing}))
        assert json.loads(socket.recv())["type"] == "content_part_buffer.append"
        assert json.loads(socket.recv())["type"] == "response.steer"
        error = {"type": "invalid_request_error", "code": "invalid_value", "message": "invalid audio"}
        socket.send(json.dumps({"type": "error", "error": error}))
        if not queued:
            assert allow_reply.wait(timeout=5)
            assert json.loads(socket.recv(timeout=5)) == {
                "type": "content_part_buffer.delete",
                "buffer_id": "later",
                "stream_id": "other",
            }
            socket.send(json.dumps({"type": "content_part_buffer.deleted", "buffer_id": "later", "stream_id": "other"}))
        if reply == "response.steer.failed":
            steer = {"previous_response_id": "resp_default", "input": "change"}
            socket.send(json.dumps({"type": reply, "sequence_number": 1, "steer": steer, "error": error}))
        elif reply == "response.steer.accepted":
            steer = {"previous_response_id": "resp_default", "id": "steer_1"}
            socket.send(json.dumps({"type": reply, "sequence_number": 1, "steer": steer}))
        else:
            socket.send(json.dumps({"type": reply, "buffer_id": "b", "expires_at": 123}))
        if queued:
            socket.send(json.dumps({"type": "response.future", "stream_id": "other", "queued": True}))
        if not queued and reply == "response.steer.failed":
            assert json.loads(socket.recv(timeout=5))["previous_response_id"] == "missing"
        assert json.loads(socket.recv(timeout=5)) == {"type": "content_part_buffer.delete", "buffer_id": "later"}
        socket.send(json.dumps({"type": "content_part_buffer.deleted", "buffer_id": "later"}))
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            other = driver.session.lane("other")
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            assert (await driver.call(lane, "recv")).type == "response.created"
            first = None
            if prior_rejection:
                await driver.call(
                    lane, "send", {"type": "response.steer", "previous_response_id": "missing", "input": "change"}
                )
                first = await driver.call(lane, "recv")
                assert first.error.param == "previous_response_id"
            await driver.call(lane, "send", {"type": "content_part_buffer.append", "buffer_id": "b", "data": "AA=="})
            await driver.call(
                lane, "send", {"type": "response.steer", "previous_response_id": "resp_default", "input": "change"}
            )
            if queued:
                assert (await driver.call(other, "recv")).queued
            delete = {"type": "content_part_buffer.delete", "buffer_id": "later"}
            steer = {"type": "response.steer", "previous_response_id": "missing", "input": "later"}
            try:
                rejection = await driver.call(lane, "recv")
                assert rejection.error.code == "invalid_value"
                if not queued:
                    # A later delete acknowledgement cannot rule out the earlier append.
                    for sender, command in ((lane, delete), (lane, steer), (other, steer)):
                        with pytest.raises(RuntimeError, match="remaining buffer and steering replies"):
                            await driver.call(sender, "send", command)
                    await driver.call(other, "send", delete)
            finally:
                allow_reply.set()
            if not queued:
                assert (await driver.call(other, "recv")).type == "content_part_buffer.deleted"
            assert (await driver.call(lane, "recv")).type == reply
            with pytest.raises(RuntimeError, match="current response"):
                await driver.call(lane, "send", {"type": "response.create", "input": "too early"})
            if not queued and reply == "response.steer.failed":
                # A retry after attribution is still unanswered when the parent completes.
                await driver.call(lane, "send", steer)
            await driver.call(lane, "send", delete)
            assert (await driver.call(lane, "recv")).type == "content_part_buffer.deleted"
            if consume_terminal:
                assert (await driver.call(lane, "recv")).type == "response.completed"
            if first is not None or reply == "content_part_buffer.appended":
                expected = first if first is not None else rejection
                with pytest.raises(ResponsesWebSocketError) as raised:
                    await driver.call(lane, "get_final_response")
                assert raised.value.event is expected
                if not consume_terminal:
                    assert (await driver.call(lane, "recv")).type == "response.completed"
                    with pytest.raises(ResponsesWebSocketError) as cached:
                        await driver.call(lane, "get_final_response")
                    assert cached.value.event is expected
            else:
                assert (await driver.call(lane, "get_final_response")).id == "resp_default"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("terminal", ["completed", "failed", "incomplete"])
@pytest.mark.parametrize("rejection_first", [False, True])
async def test_plain_steer_rejection_either_side_of_terminal(mode: str, terminal: str, rejection_first: bool) -> None:
    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.create"
        socket.send(json.dumps(response_event("created")))
        if not rejection_first:
            socket.send(json.dumps(response_event(terminal)))
        socket.send(json.dumps({"type": "response.future", "stream_id": "other", "queued": True}))
        assert json.loads(socket.recv())["type"] == "response.steer"
        error = {"type": "invalid_request_error", "code": "bad_command", "message": "missing", "param": None}
        socket.send(json.dumps({"type": "error", "error": error}))
        if rejection_first:
            socket.send(json.dumps(response_event(terminal)))
        socket.send(json.dumps({"type": "response.future", "stream_id": "other", "rejected": True}))
        assert json.loads(socket.recv())["input"] == "next"
        socket.send(json.dumps(response_event("created")))
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            other = driver.session.lane("other")
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            assert (await driver.call(lane, "recv")).type == "response.created"
            assert (await driver.call(other, "recv")).queued
            await driver.call(
                other, "send", {"type": "response.steer", "previous_response_id": "missing", "input": "change"}
            )
            assert (await driver.call(other, "recv")).rejected
            with pytest.raises(RuntimeError, match="current response"):
                await driver.call(lane, "send", {"type": "response.create", "input": "early"})
            if not rejection_first:
                assert (await driver.call(lane, "recv")).type == f"response.{terminal}"
            rejection = await driver.call(lane, "recv")
            assert rejection.error.code == "bad_command"
            if rejection_first:
                with pytest.raises(ResponsesWebSocketError) as failure:
                    await driver.call(lane, "get_final_response")
                assert failure.value.event is rejection
                with pytest.raises(RuntimeError, match="current response"):
                    await driver.call(lane, "send", {"type": "response.create", "input": "early"})
                assert (await driver.call(lane, "recv")).type == f"response.{terminal}"
                with pytest.raises(ResponsesWebSocketError) as cached:
                    await driver.call(lane, "get_final_response")
                assert cached.value.event is rejection
            await driver.call(lane, "send", {"type": "response.create", "input": "next"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_default"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("delayed", [False, True])
async def test_queued_steer_rejection_cannot_release_a_later_create(mode: str, delayed: bool) -> None:
    allow_reply = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.steer"
        if delayed:
            assert allow_reply.wait(timeout=5)
        error = {
            "type": "invalid_request_error",
            "code": "bad_command",
            "message": "missing",
            "param": "previous_response_id",
        }
        socket.send(json.dumps({"type": "error", "error": error}))
        socket.send(json.dumps({"type": "response.future", "stream_id": "other", "queued": True}))
        assert json.loads(socket.recv())["input"] == "next"
        assert json.loads(socket.recv(timeout=5))["type"] == "content_part_buffer.append"
        socket.send(json.dumps(response_event("created")))
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            other = driver.session.lane("other")
            await driver.call(
                other, "send", {"type": "response.steer", "previous_response_id": "missing", "input": "change"}
            )
            if delayed:
                try:
                    with pytest.raises(RuntimeError, match="steering"):
                        await driver.call(lane, "send", {"type": "response.create", "input": "unsafe"})
                finally:
                    allow_reply.set()
            assert (await driver.call(other, "recv")).queued
            await driver.call(lane, "send", {"type": "response.create", "input": "next"})
            assert (await driver.call(lane, "recv")).error.code == "bad_command"
            with pytest.raises(RuntimeError, match="current response"):
                await driver.call(lane, "send", {"type": "response.create", "input": "early"})
            await driver.call(lane, "send", {"type": "content_part_buffer.append", "buffer_id": "b", "data": "AA=="})
            assert (await driver.call(lane, "get_final_response")).id == "resp_default"


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_steer_waits_for_first_default_create_reply(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    started = threading.Event()
    release = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv(timeout=5))["input"] == "first"
        socket.send(json.dumps(response_event("created")))
        assert json.loads(socket.recv(timeout=5))["type"] == "response.steer"
        error = {
            "type": "invalid_request_error",
            "code": "bad_command",
            "message": "missing",
            "param": "previous_response_id",
        }
        socket.send(json.dumps({"type": "error", "error": error}))
        socket.send(json.dumps(response_event("completed")))
        assert json.loads(socket.recv(timeout=5))["input"] == "next"
        socket.send(json.dumps(response_event("created")))
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            other = driver.session.lane("other")
            steer = {"type": "response.steer", "previous_response_id": "missing", "input": "change"}
            connection = driver.session.connection._connection
            send = connection.send

            def pause_create(data: str) -> None:
                if json.loads(data).get("input") == "first":
                    started.set()
                    assert release.wait(5)
                send(data)

            async def pause_create_async(data: str) -> None:
                if json.loads(data).get("input") == "first":
                    started.set()
                    assert await asyncio.to_thread(release.wait, 5)
                await send(data)

            monkeypatch.setattr(connection, "send", pause_create if mode == "sync" else pause_create_async)
            creating = asyncio.create_task(driver.call(lane, "send", {"type": "response.create", "input": "first"}))
            try:
                assert await asyncio.to_thread(started.wait, 5)
                with pytest.raises(RuntimeError, match="default-lane create"):
                    await driver.call(other, "send", steer)
            finally:
                release.set()
                await creating
            assert (await driver.call(lane, "recv")).type == "response.created"
            await driver.call(other, "send", steer)
            assert (await driver.call(lane, "recv")).error.param == "previous_response_id"
            assert (await driver.call(lane, "recv")).type == "response.completed"
            await driver.call(lane, "send", {"type": "response.create", "input": "next"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_default"


async def test_sync_overlapping_lane_sends_cannot_reorder_reservations(monkeypatch: pytest.MonkeyPatch) -> None:
    started = threading.Event()
    release = threading.Event()
    writes: list[str] = []

    def pause_delete(data: str) -> None:
        kind = json.loads(data)["type"]
        if kind == "content_part_buffer.delete":
            started.set()
            assert release.wait(5)
        writes.append(kind)

    with script_server(lambda _socket: None) as url:
        async with session_for("sync", url) as driver:
            lane = driver.session.lane("voice")
            monkeypatch.setattr(driver.session.connection._connection, "send", pause_delete)
            deleting = asyncio.create_task(
                driver.call(lane, "send", {"type": "content_part_buffer.delete", "buffer_id": "a"})
            )
            try:
                assert await asyncio.to_thread(started.wait, 5)
                with pytest.raises(RuntimeError, match="send is already in progress"):
                    await driver.call(lane, "send", {"type": "response.create", "input": "later"})
                await driver.call(driver.session.lane("other"), "send", {"type": "response.create", "input": "other"})
            finally:
                release.set()
                await deleting
            await driver.call(lane, "send", {"type": "response.create", "input": "retry"})
            assert writes == ["response.create", "content_part_buffer.delete", "response.create"]


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("accepted", [False, True])
async def test_buffer_command_does_not_mask_an_earlier_create_or_sequenced_error(mode: str, accepted: bool) -> None:
    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv())["type"] == "response.create"
        if accepted:
            socket.send(json.dumps(response_event("created", "voice")))
        assert json.loads(socket.recv())["type"] == "content_part_buffer.append"
        socket.send(
            json.dumps(
                {
                    "type": "error",
                    "stream_id": "voice",
                    "error": {"type": "invalid_request_error", "code": "invalid_value", "message": "invalid request"},
                    **({"sequence_number": 2} if accepted else {}),
                }
            )
        )

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.lane("voice")
            await driver.call(lane, "send", {"type": "response.create", "input": "first"})
            if accepted:
                assert (await driver.call(lane, "recv")).type == "response.created"
            await driver.call(lane, "send", {"type": "content_part_buffer.append", "buffer_id": "b", "data": "AA=="})
            with pytest.raises(ResponsesWebSocketError) as raised:
                await driver.call(lane, "get_final_response")
            assert isinstance(raised.value.event, ResponseWsError)
            assert raised.value.event.error.code == "invalid_value"


@pytest.mark.parametrize("mode,stream", [("async", False), ("async", True), ("sync", True)])
@pytest.mark.parametrize("reconnect", [False, True])
async def test_append_allows_other_lanes_to_receive_during_a_file_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reconnect: bool, stream: bool, mode: str
) -> None:
    chunk = tmp_path / "chunk.pcm"
    chunk.write_bytes(b"\x00")
    reading = threading.Event()
    resume = threading.Event()
    read_bytes = anyio.Path.read_bytes

    class PausedStream(io.BytesIO):
        def read(self, size: int | None = -1, /) -> bytes:
            reading.set()
            assert resume.wait(5)
            return super().read(size)

    async def paused_read(path: anyio.Path) -> bytes:
        reading.set()
        assert await asyncio.to_thread(resume.wait, 5)
        return await read_bytes(path)

    monkeypatch.setattr(anyio.Path, "read_bytes", paused_read)

    def recover(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        assert reading.wait(5)
        if reconnect and socket.request.headers.get("X-Recovery") != "fresh":
            socket.close(code=1011)
            return
        socket.send(json.dumps({"type": "response.future", "stream_id": "other", "ready": True}))
        if not reconnect:
            assert json.loads(socket.recv(timeout=5)) == {
                "type": "content_part_buffer.append",
                "stream_id": "voice",
                "buffer_id": "b",
                "data": "AA==",
            }
        assert json.loads(socket.recv(timeout=5))["input"] == "next"
        socket.send(json.dumps(response_event("completed", "voice")))

    with script_server(script, expected_connections=2 if reconnect else 1) as url:
        async with session_for(
            mode, url, connection_options={"on_reconnecting": recover, "initial_delay": 0, "max_retries": 1}
        ) as driver:
            voice = driver.session.lane("voice")
            other = driver.session.lane("other")
            source = PausedStream(b"\x00") if stream else chunk
            append = asyncio.create_task(
                driver.call(voice, "send", {"type": "content_part_buffer.append", "buffer_id": "b", "data": source})
            )
            try:
                assert (await driver.call(other, "recv")).ready is True
                assert not append.done()
                with pytest.raises(RuntimeError, match="send is already in progress"):
                    await driver.call(voice, "send", {"type": "content_part_buffer.delete", "buffer_id": "b"})
            finally:
                resume.set()
            if reconnect:
                with pytest.raises(RuntimeError, match="connection changed"):
                    await append
            else:
                await append
            await driver.call(voice, "send", {"type": "response.create", "input": "next"})
            assert (await driver.call(voice, "get_final_response")).id == "resp_voice"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("typed", [False, True])
async def test_named_lane_preserves_reference_routed_steering(mode: str, typed: bool) -> None:
    from openai.types.responses import ResponseSteerEvent

    command = {"type": "response.steer", "previous_response_id": "resp_parent", "input": "Change course"}

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv()) == command
        socket.send(json.dumps(response_event("incomplete", "steering", id="resp_parent")))
        socket.send(json.dumps(response_event("created", "steering", id="resp_successor")))
        socket.send(json.dumps(response_event("completed", "steering", id="resp_successor")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.lane("steering")
            event = (
                ResponseSteerEvent(type="response.steer", previous_response_id="resp_parent", input="Change course")
                if typed
                else command
            )
            await driver.call(lane, "send", event)
            assert (await driver.call(lane, "get_final_response")).id == "resp_parent"
            assert (await driver.call(lane, "recv")).type == "response.created"
            with pytest.raises(RuntimeError, match="Consume the current response"):
                await driver.call(lane, "send", {"type": "response.create", "input": "Too early"})
            assert (await driver.call(lane, "get_final_response")).id == "resp_successor"
            assert "stream_id" not in command


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("delayed", [False, True])
@pytest.mark.parametrize("check_send", [False, True])
async def test_observed_successor_advances_cached_final_and_keeps_lane_owned(
    mode: str, delayed: bool, check_send: bool
) -> None:
    allow_successor = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv(timeout=5))["type"] == "response.steer"
        socket.send(json.dumps(response_event("incomplete", "steering", id="resp_parent")))
        if delayed:
            assert allow_successor.wait(5)
        socket.send(json.dumps(response_event("created", "steering", id="resp_successor")))
        # Receiving this on the default lane proves the single reader has already
        # observed the successor, without consuming any of its own lane events.
        socket.send(json.dumps({"type": "response.future", "successor_observed": True}))
        socket.send(json.dumps(response_event("completed", "steering", id="resp_successor")))
        assert json.loads(socket.recv(timeout=5))["input"] == "after successor"
        socket.send(json.dumps(response_event("completed", "steering", id="resp_after")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.lane("steering")
            await driver.call(
                lane, "send", {"type": "response.steer", "previous_response_id": "resp_parent", "input": "Steer"}
            )
            try:
                if not delayed:
                    assert (await driver.call(driver.session.default, "recv")).successor_observed
                parent = await driver.call(lane, "get_final_response")
                assert parent.id == "resp_parent"
                if delayed:
                    # No observed successor: preserve the existing cached getter.
                    assert (await driver.call(lane, "get_final_response")) is parent
                    allow_successor.set()
                    assert (await driver.call(driver.session.default, "recv")).successor_observed
                if check_send:
                    with pytest.raises(RuntimeError, match="Consume the current response"):
                        await driver.call(lane, "send", {"type": "response.create", "input": "too early"})
                successor = await driver.call(lane, "get_final_response")
                assert successor.id == "resp_successor"
                assert (await driver.call(lane, "get_final_response")) is successor
                await driver.call(lane, "send", {"type": "response.create", "input": "after successor"})
                assert (await driver.call(lane, "get_final_response")).id == "resp_after"
            finally:
                allow_successor.set()


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("scenario", SCENARIOS[:4], ids=lambda scenario: scenario["id"])
async def test_terminal_results_and_reuse(mode: str, scenario: Any) -> None:
    with scenario_server(scenario) as url:
        async with session_for(mode, url) as driver:
            lanes: dict[str | None, Any] = {None: driver.session.default}
            for turn in scenario["turns"]:
                stream_id = turn["request"].get("stream_id")
                if stream_id not in lanes:
                    lanes[stream_id] = driver.session.lane(stream_id)
                lane = lanes[stream_id]
                await driver.call(lane, "send", turn["request"])
                terminal = turn["frames"][-1]
                if terminal["type"] == "error":
                    with pytest.raises(ResponsesWebSocketError) as raised:
                        await driver.call(lane, "get_final_response")
                    assert isinstance(raised.value.event, ResponseWsError)
                    assert raised.value.event.error.code == "invalid_value"
                    assert raised.value.event.to_dict(exclude_unset=True) == terminal
                else:
                    response = await driver.call(lane, "get_final_response")
                    assert response.id == terminal["response"]["id"]
                    assert response.status == terminal["response"]["status"]


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("kind", ["completed", "failed", "incomplete"])
@pytest.mark.parametrize("include_null", [False, True], ids=["missing", "null"])
async def test_terminal_without_response_fails_while_socket_remains_open(
    mode: str, kind: str, include_null: bool
) -> None:
    def script(socket: ServerConnection) -> None:
        socket.recv(timeout=5)
        event: dict[str, Any] = {"type": f"response.{kind}", "sequence_number": 1}
        if include_null:
            event["response"] = None
        socket.send(json.dumps(event))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            await driver.call(lane, "send", {"type": "response.create", "model": "gpt-4o-mini", "input": "Hello"})
            with pytest.raises(ValueError, match="Terminal WebSocket event is missing response"):
                await driver.call(lane, "get_final_response")


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_interleaved_lanes_default_unknown_and_detach(mode: str) -> None:
    def script(socket: ServerConnection) -> None:
        first = json.loads(socket.recv(timeout=5))
        second = json.loads(socket.recv(timeout=5))
        assert first["stream_id"] == "left"
        assert second["stream_id"] == "right"
        assert second["previous_response_id"] == "resp_ancestor"
        for event in [
            response_event("created", "left"),
            response_event("created", "right"),
            {"type": "response.future", "stream_id": "right", "new_field": {"nested": True}},
            response_event("completed", "left"),
            {"type": "response.future", "unclaimed": 1},
        ]:
            socket.send(json.dumps(event))
        assert json.loads(socket.recv(timeout=5))["type"] == "response.create"
        socket.send(json.dumps(response_event("completed", "right")))
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            left = driver.session.lane("left")
            right = driver.session.lane("right")
            await driver.call(left, "send", {"type": "response.create", "model": "gpt-4o-mini", "input": "left"})
            await driver.call(right, "send", {"type": "response.create", "previous_response_id": "resp_ancestor"})
            assert (await driver.call(right, "recv")).type == "response.created"
            unknown = await driver.call(right, "recv")
            assert unknown.to_dict(exclude_unset=True)["new_field"] == {"nested": True}
            assert (await driver.call(left, "get_final_response")).id == "resp_left"
            left.close()
            left.close()
            assert (await driver.call(driver.session.default, "recv")).unclaimed == 1
            await driver.call(driver.session.default, "send", {"type": "response.create"})
            assert (await driver.call(right, "get_final_response")).id == "resp_right"
            assert (await driver.call(driver.session.default, "get_final_response")).id == "resp_default"
            with pytest.raises(EOFError, match="detached"):
                await driver.call(left, "recv")


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_wait_cancellation_does_not_lose_event_or_close_other_lane(mode: str) -> None:
    release = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert release.wait(5)
        socket.send(json.dumps(response_event("completed", "waiter")))
        socket.send(json.dumps(response_event("completed", "other")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            waiter = driver.session.lane("waiter")
            other = driver.session.lane("other")
            if mode == "async":
                pending = asyncio.create_task(waiter.get_final_response())
                await asyncio.sleep(0)
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await pending
            else:
                with pytest.raises(TimeoutError):
                    await asyncio.to_thread(waiter.recv, timeout=0.01)
            release.set()
            assert (await driver.call(waiter, "get_final_response")).id == "resp_waiter"
            waiter.close()
            assert (await driver.call(other, "get_final_response")).id == "resp_other"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("limit", ["max_events_per_lane", "max_events", "max_bytes_per_lane", "max_bytes"])
async def test_queue_overflow_is_explicit_and_stops_reader(mode: str, limit: str) -> None:
    sent = threading.Event()

    def script(socket: ServerConnection) -> None:
        socket.send(json.dumps({"type": "response.future", "padding": "x" * 100}))
        if limit in {"max_events_per_lane", "max_events"}:
            socket.send(json.dumps({"type": "response.future", "padding": "y" * 100}))
        sent.set()

    with script_server(script) as url:
        async with session_for(mode, url, replace(LIMITS, **{limit: 1})) as driver:
            assert await asyncio.to_thread(sent.wait, 5)
            # Wait for the physical reader to observe the overflow, independently
            # of whether one event fit before the configured overflow.
            for _ in range(500):
                if driver.session._router.ended:
                    break
                await asyncio.sleep(0.01)
            with pytest.raises(ResponsesWebSocketBufferError):
                while True:
                    await driver.call(driver.session.default, "recv")


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_accumulation_bound_preserves_raw_event_and_socket(mode: str) -> None:
    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv(timeout=5))["stream_id"] == "large"
        socket.send(json.dumps(response_event("created", "large")))
        assert json.loads(socket.recv(timeout=5))["stream_id"] == "small"
        socket.send(json.dumps({"type": "response.future", "stream_id": "small", "value": 7}))

    with script_server(script) as url:
        async with session_for(mode, url, replace(LIMITS, max_response_bytes=1)) as driver:
            large = driver.session.lane("large")
            small = driver.session.lane("small")
            await driver.call(large, "send", {"type": "response.create"})
            raw = await driver.call(large, "recv")
            assert raw.type == "response.created"
            with pytest.raises(ResponsesWebSocketBufferError, match="max_response_bytes"):
                await driver.call(large, "get_final_response")
            large.close()
            await driver.call(small, "send", {"type": "response.create"})
            assert (await driver.call(small, "recv")).value == 7


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_accumulates_final_items_and_multipart_output_without_mutating_events(mode: str) -> None:
    message: dict[str, Any] = {
        "id": "msg_text",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [
            {"type": "output_text", "text": "one", "annotations": [], "logprobs": []},
            {"type": "output_text", "text": "two", "annotations": [], "logprobs": []},
        ],
    }
    tool = {"id": "fc_1", "type": "function_call", "call_id": "call_1", "name": "lookup", "arguments": '{"x":1}'}

    def script(socket: ServerConnection) -> None:
        socket.recv(timeout=5)
        frames: list[dict[str, Any]] = [
            response_event("created", metadata={"stage": "initial"}),
            {"type": "response.output_item.done", "output_index": 0, "sequence_number": 2, "item": message},
            {"type": "response.output_item.done", "output_index": 1, "sequence_number": 3, "item": tool},
            response_event("completed"),
        ]
        del frames[-1]["response"]["output"]
        for frame in frames:
            socket.send(json.dumps(frame))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            await driver.call(lane, "send", {"type": "response.create"})
            created = await driver.call(lane, "recv")
            assert created.response.metadata == {"stage": "initial"}
            created.response.id = "edited_by_caller"
            message_event = await driver.call(lane, "recv")
            message_event.item.content[0].text = "edited_by_caller"
            await driver.call(lane, "recv")
            terminal = await driver.call(lane, "recv")
            assert "output" not in terminal.response.to_dict(exclude_unset=True)
            final = await driver.call(lane, "get_final_response")
            assert final.id == "resp_default"
            assert final.output[0].content[0].text == "one"
            assert final.output[0].content[1].text == "two"
            assert final.output[1].arguments == '{"x":1}'


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_one_session_per_connection_and_duplicate_lane_rejected(mode: str) -> None:
    connected = threading.Event()
    with script_server(lambda _: connected.set()) as url:
        async with session_for(mode, url) as driver:
            assert await asyncio.to_thread(connected.wait, 5)
            lane = driver.session.lane("existing")
            with pytest.raises(ValueError, match="already registered"):
                driver.session.lane("existing")
            with pytest.raises(ValueError, match="does not match"):
                await driver.call(lane, "send", {"type": "response.create", "stream_id": "other"})
            duplicate = type(driver.session)(driver.session.connection, limits=LIMITS)
            with pytest.raises(RuntimeError, match="already has"):
                if mode == "sync":
                    duplicate.__enter__()
                else:
                    await duplicate.__aenter__()


@pytest.mark.parametrize(
    "limit", ["max_lanes", "max_events_per_lane", "max_events", "max_bytes_per_lane", "max_bytes", "max_response_bytes"]
)
@pytest.mark.parametrize("value", [0, -1, True, 1.5, "1"])
def test_invalid_limits_rejected(limit: str, value: Any) -> None:
    with pytest.raises(ValueError, match="positive integers"):
        replace(LIMITS, **{limit: value})


@pytest.mark.parametrize("limit", ["max_lanes", "max_events_per_lane", "max_events", "max_bytes_per_lane", "max_bytes"])
def test_queue_and_lane_limits_cannot_be_unbounded(limit: str) -> None:
    with pytest.raises(ValueError, match="positive integers"):
        replace(LIMITS, **{limit: None})


async def test_async_cancelled_close_retains_ownership_until_cleanup(monkeypatch: pytest.MonkeyPatch) -> None:
    close_started = asyncio.Event()
    finish_close = asyncio.Event()
    close_finished = asyncio.Event()
    peer_closed = threading.Event()

    def script(socket: ServerConnection) -> None:
        with pytest.raises(ConnectionClosedOK):
            socket.recv(timeout=5)
        peer_closed.set()

    with script_server(script) as url:
        async with session_for("async", url) as driver:
            session = driver.session
            connection = session.connection
            transport_close = connection._connection.close

            async def delayed_close(*, code: int = 1000, reason: str = "") -> None:
                close_started.set()
                await finish_close.wait()
                await transport_close(code=code, reason=reason)
                close_finished.set()

            monkeypatch.setattr(connection._connection, "close", delayed_close)
            closing = asyncio.create_task(session.close())
            duplicate = AsyncResponsesWebSocketSession(connection, limits=LIMITS)
            try:
                await asyncio.wait_for(close_started.wait(), timeout=5)
                closing.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await closing
                with pytest.raises(RuntimeError, match="already has a WebSocket session"):
                    await duplicate.__aenter__()

                retry = asyncio.create_task(session.close())
                await asyncio.sleep(0)
                assert not retry.done()
                finish_close.set()
                await asyncio.wait_for(retry, timeout=5)
                assert close_finished.is_set()
                assert await asyncio.to_thread(peer_closed.wait, 5)

                async with AsyncResponsesWebSocketSession(connection, limits=LIMITS):
                    # Re-closing the old session cannot release its successor's claim.
                    await session.close()
                    with pytest.raises(RuntimeError, match="already has a WebSocket session"):
                        await AsyncResponsesWebSocketSession(connection, limits=LIMITS).__aenter__()
            finally:
                finish_close.set()
                await session.close()
                if duplicate._task is not None:
                    await duplicate.close()


async def test_sync_close_interrupts_reconnect_backoff() -> None:
    reconnecting = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> None:
        reconnecting.set()

    def script(socket: ServerConnection) -> None:
        socket.recv(timeout=5)
        socket.close(code=1011)

    with script_server(script) as url:
        async with session_for(
            "sync", url, connection_options={"on_reconnecting": reconnect, "initial_delay": 10, "max_delay": 10}
        ) as driver:
            session = driver.session
            await driver.call(session.default, "send", {"type": "response.create", "input": "close during backoff"})
            assert await asyncio.to_thread(reconnecting.wait, 5)
            await asyncio.to_thread(session.close)
            assert not session._thread.is_alive()
            # A stopped reader must no longer own the connection's session claim.
            with ResponsesWebSocketSession(session.connection, limits=LIMITS):
                pass


@pytest.mark.parametrize("close_deadline", [False, True])
async def test_sync_close_during_replacement_handshake(monkeypatch: pytest.MonkeyPatch, close_deadline: bool) -> None:
    disconnect = threading.Event()
    opening = threading.Event()
    release_open = threading.Event()
    closing = threading.Event()
    replacement_accepted = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") != "fresh":
            assert disconnect.wait(5)
            socket.close(code=1011)
        else:
            replacement_accepted.set()

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            "sync", url, connection_options={"on_reconnecting": reconnect, "initial_delay": 0}
        ) as driver:
            session = driver.session
            connection = session.connection
            make_ws = connection._make_ws
            close = connection.close
            join = session._thread.join

            def delayed_open(query: Any, headers: Any) -> Any:
                opening.set()
                assert release_open.wait(5)
                socket = make_ws(query, headers)
                assert replacement_accepted.wait(5)
                return socket

            def observed_close() -> None:
                try:
                    close()
                finally:
                    closing.set()

            monkeypatch.setattr(connection, "_make_ws", delayed_open)
            monkeypatch.setattr(connection, "close", observed_close)
            if close_deadline:
                # Exercise the bounded-close failure without waiting five seconds.
                def bounded_join(timeout: float) -> None:
                    join(timeout=min(timeout, 0.01))

                monkeypatch.setattr(session._thread, "join", bounded_join)
            disconnect.set()
            assert await asyncio.to_thread(opening.wait, 5)
            stopped = asyncio.create_task(asyncio.to_thread(session.close))
            try:
                assert await asyncio.to_thread(closing.wait, 5)
                if close_deadline:
                    with pytest.raises(RuntimeError, match="reader did not stop"):
                        await stopped
                    # A still-running reader retains ownership until it actually exits.
                    with pytest.raises(RuntimeError, match="already has a WebSocket session"):
                        ResponsesWebSocketSession(connection, limits=LIMITS).__enter__()
                release_open.set()
                await asyncio.to_thread(join, 5)
                if not close_deadline:
                    await stopped
                assert not session._thread.is_alive()
                await asyncio.to_thread(session.close)
                with ResponsesWebSocketSession(connection, limits=LIMITS):
                    pass
            finally:
                release_open.set()
                await asyncio.to_thread(join, 5)
                monkeypatch.setattr(session._thread, "join", join)


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("close_code", [1011, 1001], ids=["error-close", "recoverable-clean-close"])
async def test_default_lane_can_be_recreated_after_recovery(mode: str, close_code: int) -> None:
    disconnect = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") != "fresh":
            assert json.loads(socket.recv(timeout=5))["input"] == "lost response"
            assert disconnect.wait(5)
            socket.close(code=close_code)
            return
        socket.send(json.dumps({"type": "response.future", "stream_id": "observer", "restored": True}))
        assert json.loads(socket.recv(timeout=5)) == {"type": "response.create", "input": "restored context"}
        socket.send(json.dumps({"type": "response.future", "stream_id": "unregistered"}))
        socket.send(json.dumps(response_event("completed", id="resp_restored")))

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            mode, url, connection_options={"on_reconnecting": reconnect, "initial_delay": 0, "max_retries": 1}
        ) as driver:
            observer = driver.session.lane("observer")
            old = driver.session.default
            await driver.call(old, "send", {"type": "response.create", "input": "lost response"})
            old.close()
            disconnect.set()
            assert (await driver.call(observer, "recv")).restored is True
            with pytest.raises(RuntimeError, match="default lane"):
                await driver.call(
                    observer, "send", {"type": "response.steer", "previous_response_id": "missing", "input": "change"}
                )
            restored = driver.session.lane()
            assert restored is driver.session.default
            assert restored is not old
            with pytest.raises(EOFError, match="detached"):
                await driver.call(old, "recv")
            await driver.call(restored, "send", {"type": "response.create", "input": "restored context"})
            assert (await driver.call(restored, "recv")).stream_id == "unregistered"
            assert (await driver.call(restored, "get_final_response")).id == "resp_restored"


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_recovery_send_is_rejected_without_reserving_or_queueing(
    mode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    start = threading.Event()
    recovering = threading.Event()
    allow_reconnect = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        recovering.set()
        return {"extra_headers": {"X-Recovery": "ready"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") != "ready":
            assert start.wait(5)
            socket.close(code=1011)
            return
        socket.send(json.dumps({"type": "response.future", "ready": True}))
        assert json.loads(socket.recv(timeout=5))["input"] == "accepted after recovery"
        socket.send(json.dumps({"type": "response.future", "accepted": True}))

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            mode, url, connection_options={"on_reconnecting": reconnect, "initial_delay": 0, "max_retries": 1}
        ) as driver:
            connection = driver.session.connection
            original_make = connection._make_ws
            if mode == "sync":

                def make(*args: Any) -> Any:
                    assert allow_reconnect.wait(5)
                    return original_make(*args)

                monkeypatch.setattr(connection, "_make_ws", make)
            else:

                async def make_async(*args: Any) -> Any:
                    assert await asyncio.to_thread(allow_reconnect.wait, 5)
                    return await original_make(*args)

                monkeypatch.setattr(connection, "_make_ws", make_async)
            start.set()
            assert await asyncio.to_thread(recovering.wait, 5)
            lane = driver.session.default
            try:
                with pytest.raises(RuntimeError, match="reconnecting"):
                    await driver.call(lane, "send", {"type": "response.create", "input": "must not be queued"})
            finally:
                allow_reconnect.set()
            assert (await driver.call(lane, "recv")).ready is True
            await driver.call(lane, "send", {"type": "response.create", "input": "accepted after recovery"})
            assert (await driver.call(lane, "recv")).accepted is True


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_uncertain_send_is_not_replayed_after_existing_recovery(
    mode: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    part = {"type": "content_part_buffer_reference", "buffer_id": "b"}
    original_input = [{"role": "user", "content": [part]}]

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        assert socket.request.headers["Authorization"] == "Bearer fake-contract-key"
        assert socket.request.headers["X-Client-Only"] == "retained"
        if socket.request.headers.get("X-Recovery") == "fresh":
            # The first create reached the peer, but the client saw a write
            # failure. Recovery must not execute the same request a second time.
            with pytest.raises(TimeoutError):
                socket.recv(timeout=0.1)
            socket.send(json.dumps({"type": "response.future", "restored": True}))
            assert json.loads(socket.recv(timeout=5)) == {"type": "content_part_buffer.delete", "buffer_id": "b"}
            error = {
                "type": "invalid_request_error",
                "code": "buffer_not_found",
                "message": "no such buffer on the new socket",
                "details": {"buffer_id": "b"},
            }
            socket.send(json.dumps({"type": "error", "error": error}))
        else:
            assert json.loads(socket.recv(timeout=5))["input"] == original_input
            socket.close(code=1011)

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            mode,
            url,
            connection_options={
                "on_reconnecting": reconnect,
                "initial_delay": 0,
                "max_retries": 1,
            },
            client_headers={"x-recovery": "client", "X-Client-Only": "retained"},
        ) as driver:
            transport = driver.session.connection._connection
            original_send = transport.send
            if mode == "sync":

                def uncertain_send(data: Any) -> None:
                    original_send(data)
                    raise OSError("Synthetic failure after write")

                monkeypatch.setattr(transport, "send", uncertain_send)
            else:

                async def uncertain_async_send(data: Any) -> None:
                    await original_send(data)
                    raise OSError("Synthetic failure after write")

                monkeypatch.setattr(transport, "send", uncertain_async_send)
            lane = driver.session.default
            with pytest.raises(OSError, match="Synthetic failure after write"):
                await driver.call(lane, "send", {"type": "response.create", "input": original_input})
            assert (await driver.call(lane, "recv")).restored is True
            await driver.call(lane, "send", {"type": "content_part_buffer.delete", "buffer_id": "b"})
            assert (await driver.call(lane, "recv")).error.code == "buffer_not_found"
            with pytest.raises(RuntimeError, match="current response"):
                await driver.call(lane, "send", {"type": "response.create"})


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("beta", [False, True], ids=["stable", "beta"])
@pytest.mark.parametrize("raw", [False, True], ids=["typed", "raw"])
async def test_connection_does_not_replay_an_uncertain_create(
    mode: str, beta: bool, raw: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[dict[str, Any]] = []

    def reject_raw(_data: bytes | str) -> None:
        raise ValueError("Synthetic application policy: raw sends are disabled")

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") == "fresh":
            socket.send(json.dumps({"type": "response.future", "restored": True}))
            while True:
                received = json.loads(socket.recv(timeout=5))
                requests.append(received)
                if received == fresh_request:
                    break
        else:
            requests.append(json.loads(socket.recv(timeout=5)))
            socket.close(code=1011)

    request = {"type": "response.create", "input": "synthetic uncertain request"}
    fresh_request = {"type": "response.create", "input": "synthetic fresh work"}
    with script_server(script, expected_connections=2) as url:
        if mode == "sync":
            with OpenAI(api_key="fake-key", base_url=url, http_client=httpx2.Client(trust_env=False)) as client:
                resource = client.beta.responses if beta else client.responses
                with resource.connect(on_reconnecting=reconnect, initial_delay=0, max_retries=1) as connection:
                    if not raw:
                        monkeypatch.setattr(connection, "send_raw", reject_raw)
                    original_send = connection._connection.send

                    def uncertain_send(data: Any) -> None:
                        original_send(data)
                        raise OSError("Synthetic failure after write")

                    monkeypatch.setattr(connection._connection, "send", uncertain_send)
                    with pytest.raises(OSError, match="Synthetic failure after write"):
                        if raw:
                            connection.send_raw(json.dumps(request))
                        else:
                            connection.send({"type": "response.create", "input": "synthetic uncertain request"})
                    assert next(iter(connection)).to_dict()["restored"] is True
                    if raw:
                        connection.send_raw(json.dumps(fresh_request))
                    else:
                        connection.send({"type": "response.create", "input": "synthetic fresh work"})
        else:
            async with AsyncOpenAI(
                api_key="fake-key", base_url=url, http_client=httpx2.AsyncClient(trust_env=False)
            ) as async_client:
                async_resource = async_client.beta.responses if beta else async_client.responses
                async with async_resource.connect(
                    on_reconnecting=reconnect, initial_delay=0, max_retries=1
                ) as async_connection:
                    if not raw:
                        monkeypatch.setattr(async_connection, "send_raw", reject_raw)
                    original_async_send = async_connection._connection.send

                    async def uncertain_async_send(data: Any) -> None:
                        await original_async_send(data)
                        raise OSError("Synthetic failure after write")

                    monkeypatch.setattr(async_connection._connection, "send", uncertain_async_send)
                    with pytest.raises(OSError, match="Synthetic failure after write"):
                        if raw:
                            await async_connection.send_raw(json.dumps(request))
                        else:
                            await async_connection.send(
                                {"type": "response.create", "input": "synthetic uncertain request"}
                            )
                    event = await asyncio.wait_for(anext(aiter(async_connection)), timeout=5)
                    assert event.to_dict()["restored"] is True
                    if raw:
                        await async_connection.send_raw(json.dumps(fresh_request))
                    else:
                        await async_connection.send({"type": "response.create", "input": "synthetic fresh work"})

    assert requests == [request, fresh_request]


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_early_clean_close_is_not_a_completed_response(mode: str) -> None:
    def script(socket: ServerConnection) -> None:
        socket.recv(timeout=5)
        socket.send(json.dumps(response_event("created")))
        socket.close()

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            lane = driver.session.default
            await driver.call(lane, "send", {"type": "response.create"})
            with pytest.raises(EOFError, match="connection closed"):
                await driver.call(lane, "get_final_response")


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_closed_idle_lanes_keep_their_ids_and_capacity(mode: str) -> None:
    connected = threading.Event()
    with script_server(lambda _: connected.set()) as url:
        async with session_for(mode, url, replace(LIMITS, max_lanes=2)) as driver:
            assert await asyncio.to_thread(connected.wait, 5)
            lane = driver.session.lane("one")
            with pytest.raises(ResponsesWebSocketBufferError, match="max_lanes"):
                driver.session.lane("two")
            lane.close()
            driver.session.default.close()
            for stream_id in [None, "one"]:
                with pytest.raises(ValueError, match="already registered"):
                    driver.session.lane(stream_id)
            with pytest.raises(ResponsesWebSocketBufferError, match="max_lanes"):
                driver.session.lane("two")


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("terminal", ["completed", "failed", "incomplete", "error"])
async def test_detached_active_lane_reserves_id_and_capacity_after_terminal(mode: str, terminal: str) -> None:
    release = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv(timeout=5))["stream_id"] == "worker"
        assert release.wait(5)
        socket.send(json.dumps(response_event("created", "worker", id="resp_old")))
        event = (
            {"type": "error", "stream_id": "worker", "error": {"code": "invalid_value", "message": "synthetic"}}
            if terminal == "error"
            else response_event(terminal, "worker", id="resp_old")
        )
        socket.send(json.dumps(event))

    with script_server(script) as url:
        async with session_for(mode, url, replace(LIMITS, max_lanes=2)) as driver:
            old = driver.session.lane("worker")
            await driver.call(old, "send", {"type": "response.create"})
            old.close()
            try:
                with pytest.raises(ValueError, match="already registered"):
                    driver.session.lane("worker")
                with pytest.raises(ResponsesWebSocketBufferError, match="max_lanes"):
                    driver.session.lane("another")
            finally:
                release.set()
            # Detached named events remain inspectable without owning a new lane.
            assert (await driver.call(driver.session.default, "recv")).response.id == "resp_old"
            assert (await driver.call(driver.session.default, "recv")).type == (
                "error" if terminal == "error" else f"response.{terminal}"
            )
            with pytest.raises(ValueError, match="already registered"):
                driver.session.lane("worker")
            with pytest.raises(ResponsesWebSocketBufferError, match="max_lanes"):
                driver.session.lane("another")


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("successor", [False, True])
async def test_detached_lane_reservation_survives_unconsumed_terminal(mode: str, successor: bool) -> None:
    release = threading.Event()

    def script(socket: ServerConnection) -> None:
        socket.recv(timeout=5)
        socket.send(json.dumps(response_event("created", "worker", id="resp_old")))
        socket.send(json.dumps(response_event("completed", "worker", id="resp_old")))
        if successor:
            socket.send(json.dumps(response_event("created", "worker", id="resp_successor")))
        socket.send(json.dumps({"type": "response.future", "checkpoint": True}))
        assert release.wait(5)
        if successor:
            socket.send(json.dumps(response_event("completed", "worker", id="resp_successor")))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            old = driver.session.lane("worker")
            await driver.call(old, "send", {"type": "response.create"})
            assert (await driver.call(driver.session.default, "recv")).checkpoint
            old.close()
            try:
                with pytest.raises(ValueError, match="already registered"):
                    driver.session.lane("worker")
            finally:
                release.set()
            if successor:
                assert (await driver.call(driver.session.default, "recv")).response.id == "resp_successor"
            with pytest.raises(ValueError, match="already registered"):
                driver.session.lane("worker")


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("terminal", ["completed", "incomplete"])
@pytest.mark.parametrize("stream_id", [None, "worker"])
async def test_closed_lane_cannot_be_reassigned_before_delayed_steering_successor(
    mode: str, terminal: str, stream_id: str | None
) -> None:
    release = threading.Event()

    def script(socket: ServerConnection) -> None:
        assert json.loads(socket.recv(timeout=5)).get("stream_id") == stream_id
        socket.send(json.dumps(response_event("created", stream_id, id="resp_parent")))
        assert json.loads(socket.recv(timeout=5)) == {
            "type": "response.steer",
            "previous_response_id": "resp_parent",
            "input": "Change course",
        }
        socket.send(json.dumps(response_event(terminal, stream_id, id="resp_parent")))
        assert release.wait(5)
        socket.send(json.dumps(response_event("created", stream_id, id="resp_successor")))
        socket.send(json.dumps(response_event("completed", stream_id, id="resp_successor")))
        socket.send(json.dumps({"type": "response.future", "stream_id": "observer", "finished": True}))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            observer = driver.session.lane("observer")
            old = driver.session.default if stream_id is None else driver.session.lane(stream_id)
            await driver.call(old, "send", {"type": "response.create"})
            assert (await driver.call(old, "recv")).response.id == "resp_parent"
            await driver.call(
                old,
                "send",
                {"type": "response.steer", "previous_response_id": "resp_parent", "input": "Change course"},
            )
            assert (await driver.call(old, "get_final_response")).id == "resp_parent"
            old.close()
            try:
                with pytest.raises(ValueError, match="already registered"):
                    driver.session.lane(stream_id)
            finally:
                release.set()
            if stream_id is not None:
                for kind in ["created", "completed"]:
                    event = await driver.call(driver.session.default, "recv")
                    assert event.type == f"response.{kind}"
                    assert event.response.id == "resp_successor"
            assert (await driver.call(observer, "recv")).finished
            with pytest.raises(ValueError, match="already registered"):
                driver.session.lane(stream_id)


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_lane_ids_are_validated_before_reserving_capacity(mode: str) -> None:
    def script(socket: ServerConnection) -> None:
        for stream_id in ["a", "AZaz09_.-" + "x" * 247]:
            assert json.loads(socket.recv(timeout=5))["stream_id"] == stream_id
            socket.send(json.dumps(response_event("completed", stream_id)))

    with script_server(script) as url:
        async with session_for(mode, url, replace(LIMITS, max_lanes=3)) as driver:
            invalid_ids: list[object] = [
                0,
                False,
                [],
                {},
                b"worker",
                "",
                "x" * 257,
                "bad id",
                "bad\n",
                "bad\x00",
                "café",
                "K",
            ]
            for invalid in invalid_ids:
                with pytest.raises(ValueError, match="stream_id"):
                    driver.session.lane(invalid)
            for stream_id in ["a", "AZaz09_.-" + "x" * 247]:
                lane = driver.session.lane(stream_id)
                await driver.call(lane, "send", {"type": "response.create"})
                assert (await driver.call(lane, "get_final_response")).id == f"resp_{stream_id}"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("active", [False, True])
async def test_detached_lane_is_released_after_reconnect(mode: str, active: bool) -> None:
    disconnect = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") != "fresh":
            if active:
                socket.recv(timeout=5)
            assert disconnect.wait(5)
            socket.close(code=1011)
            return
        socket.send(json.dumps({"type": "response.future", "restored": True}))
        assert json.loads(socket.recv(timeout=5))["stream_id"] == "worker"
        socket.send(json.dumps(response_event("completed", "worker", id="resp_restored")))

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            mode,
            url,
            replace(LIMITS, max_lanes=2),
            connection_options={"on_reconnecting": reconnect, "initial_delay": 0, "max_retries": 1},
        ) as driver:
            old = driver.session.lane("worker")
            if active:
                await driver.call(old, "send", {"type": "response.create"})
            old.close()
            disconnect.set()
            assert (await driver.call(driver.session.default, "recv")).restored
            new = driver.session.lane("worker")
            await driver.call(new, "send", {"type": "response.create"})
            assert (await driver.call(new, "get_final_response")).id == "resp_restored"


@pytest.mark.parametrize("send", [False, True])
@pytest.mark.parametrize("registered_before_reconnect", [False, True])
async def test_sync_reconnect_preserves_lanes_registered_on_replacement_socket(
    send: bool,
    registered_before_reconnect: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    disconnect = threading.Event()
    cleanup_started = threading.Event()
    allow_cleanup = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") != "fresh":
            assert disconnect.wait(5)
            socket.close(code=1011)
            return
        if send:
            assert json.loads(socket.recv(timeout=5))["stream_id"] == "new"
        socket.send(json.dumps({"type": "response.future", "restored": True}))

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            "sync",
            url,
            connection_options={"on_reconnecting": reconnect, "initial_delay": 0, "max_retries": 1},
        ) as driver:
            router = driver.session._router
            reconnected = router.reconnected
            new = driver.session.lane("new") if registered_before_reconnect else None

            def delayed_cleanup(connection: object) -> None:
                cleanup_started.set()
                assert allow_cleanup.wait(5)
                reconnected(connection)

            monkeypatch.setattr(router, "reconnected", delayed_cleanup)
            disconnect.set()
            try:
                assert await asyncio.to_thread(cleanup_started.wait, 5)
                if new is None:
                    new = driver.session.lane("new")
                if send:
                    await driver.call(new, "send", {"type": "response.create"})
                new.close()
            finally:
                allow_cleanup.set()
            assert (await driver.call(driver.session.default, "recv")).restored
            with pytest.raises(ValueError, match="already registered"):
                driver.session.lane("new")


@pytest.mark.parametrize("mode", ["sync", "async"])
async def test_custom_upgrade_headers_preserve_auth_and_connection_precedence(mode: str) -> None:
    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        headers = socket.request.headers
        assert headers["Authorization"] == "Bearer fake-contract-key"
        assert headers["X-Customer-Header"] == "connection value"
        assert headers["X-Client-Only"] == "from client"
        assert headers["X-Connection-Only"] == "from connection"
        assert headers.get_all("X-Customer-Header") == ["connection value"]
        assert "X-Omit-Me" not in headers
        assert "User-Agent" not in headers
        socket.recv(timeout=5)
        socket.send(json.dumps(response_event("completed")))

    with script_server(script) as url:
        async with session_for(
            mode,
            url,
            client_headers={
                "x-customer-header": "client value",
                "X-Client-Only": "from client",
                "X-Omit-Me": "removed",
            },
            connection_headers={
                "X-Customer-Header": "connection value",
                "X-Connection-Only": "from connection",
                "x-omit-me": omit,
                "user-agent": omit,
            },
        ) as driver:
            await driver.call(driver.session.default, "send", {"type": "response.create"})
            assert (await driver.call(driver.session.default, "get_final_response")).id == "resp_default"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("inspect_raw", [False, True])
async def test_detached_lane_events_do_not_change_default_response(mode: str, inspect_raw: bool) -> None:
    release = threading.Event()
    orphaned = [
        response_event("created", "detached"),
        response_event("completed", "detached"),
        {"type": "error", "stream_id": "detached", "error": {"code": "invalid_value", "message": "synthetic"}},
    ]

    def script(socket: ServerConnection) -> None:
        socket.recv(timeout=5)
        socket.recv(timeout=5)
        socket.send(json.dumps(response_event("created")))
        socket.send(
            json.dumps(
                {
                    "type": "response.output_item.done",
                    "output_index": 0,
                    "sequence_number": 2,
                    "item": {
                        "type": "function_call",
                        "id": "fc_1",
                        "call_id": "call_1",
                        "name": "lookup",
                        "arguments": "{}",
                    },
                }
            )
        )
        assert release.wait(5)
        for event in orphaned:
            socket.send(json.dumps(event))
        terminal = response_event("completed")
        del terminal["response"]["output"]
        socket.send(json.dumps(terminal))

    with script_server(script) as url:
        async with session_for(mode, url) as driver:
            default = driver.session.default
            detached = driver.session.lane("detached")
            await driver.call(default, "send", {"type": "response.create"})
            await driver.call(detached, "send", {"type": "response.create"})
            await driver.call(default, "recv")
            await driver.call(default, "recv")
            detached.close()
            release.set()
            if inspect_raw:
                for expected in orphaned:
                    assert (await driver.call(default, "recv")).to_dict(exclude_unset=True) == expected
                with pytest.raises(RuntimeError, match="current response"):
                    await driver.call(default, "send", {"type": "response.create"})
            final = await driver.call(default, "get_final_response")
            assert final.id == "resp_default"
            assert final.output[0].call_id == "call_1"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("overflow", [False, True])
async def test_queue_budget_counts_received_utf8_bytes(mode: str, overflow: bool) -> None:
    frame = json.dumps(
        {"type": "response.future", "value": "\u00e9\U0001f600"}, ensure_ascii=False, separators=(",", ":")
    )
    budget = len(frame.encode("utf-8")) - int(overflow)

    def script(socket: ServerConnection) -> None:
        socket.send(frame)

    with script_server(script) as url:
        async with session_for(mode, url, replace(LIMITS, max_bytes_per_lane=budget)) as driver:
            if overflow:
                with pytest.raises(ResponsesWebSocketBufferError):
                    await driver.call(driver.session.default, "recv")
            else:
                assert (await driver.call(driver.session.default, "recv")).value == "\u00e9\U0001f600"


@pytest.mark.parametrize("mode", ["sync", "async"])
@pytest.mark.parametrize("response_limit", ["default", "unlimited", "exact", "overflow"])
async def test_large_response_with_documented_transport_options(mode: str, response_limit: str) -> None:
    text = "x" * (2 * 1024 * 1024)
    output: list[dict[str, Any]] = [
        {
            "type": "message",
            "id": "msg_large",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": [], "logprobs": []}],
        }
    ]
    created = json.dumps(response_event("created")).encode("utf-8")
    frame = json.dumps(response_event("completed", output=output)).encode("utf-8")
    release = threading.Event()
    limits = ResponsesWebSocketLimits(
        max_lanes=LIMITS.max_lanes,
        max_events_per_lane=LIMITS.max_events_per_lane,
        max_events=LIMITS.max_events,
        max_bytes_per_lane=len(frame),
        max_bytes=len(frame),
    )
    if response_limit != "default":
        budget = (
            None if response_limit == "unlimited" else len(created) + len(frame) - int(response_limit == "overflow")
        )
        limits = replace(limits, max_response_bytes=budget)

    def script(socket: ServerConnection) -> None:
        socket.recv(timeout=5)
        socket.send(created)
        # Drain the first event so queue limits do not mask accumulation behavior.
        assert release.wait(5)
        socket.send(frame)

    with script_server(script) as url:
        async with session_for(
            mode,
            url,
            limits,
            connection_options={"websocket_connection_options": {"max_size": None}},
        ) as driver:
            await driver.call(driver.session.default, "send", {"type": "response.create"})
            assert (await driver.call(driver.session.default, "recv")).type == "response.created"
            release.set()
            if response_limit == "overflow":
                with pytest.raises(ResponsesWebSocketBufferError, match="max_response_bytes"):
                    await driver.call(driver.session.default, "get_final_response")
            else:
                response = await driver.call(driver.session.default, "get_final_response")
                assert response.output[0].content[0].text == text


async def test_sync_close_progresses_while_command_iterable_is_paused() -> None:
    entered = threading.Event()
    release = threading.Event()
    peer_ready = threading.Event()

    def tools() -> Generator[dict[str, Any], None, None]:
        entered.set()
        assert release.wait(10)
        yield {"type": "web_search"}

    def script(socket: ServerConnection) -> None:
        # Closing during serialization must not send a request.
        peer_ready.set()
        with pytest.raises(ConnectionClosedOK):
            socket.recv(timeout=10)

    with script_server(script) as url:
        async with session_for("sync", url) as driver:
            assert await asyncio.to_thread(peer_ready.wait, 5), "WebSocket peer didn't start"
            send = asyncio.create_task(
                driver.call(driver.session.default, "send", {"type": "response.create", "tools": tools()})
            )
            close = None
            try:
                assert await asyncio.to_thread(entered.wait, 5)
                close = asyncio.create_task(asyncio.to_thread(driver.session.close))
                await asyncio.wait_for(asyncio.shield(close), timeout=5)
            finally:
                release.set()
                if close is not None:
                    await close
                with pytest.raises(RuntimeError, match="not active"):
                    await send


async def test_sync_recovery_start_during_serialization_preserves_lane() -> None:
    disconnect = threading.Event()
    reconnecting = threading.Event()
    continue_recovery = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        reconnecting.set()
        assert continue_recovery.wait(10)
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def tools() -> Generator[dict[str, Any], None, None]:
        disconnect.set()
        assert reconnecting.wait(5)
        yield {"type": "web_search"}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") != "fresh":
            assert disconnect.wait(5)
            socket.close(code=1011)
            return
        socket.send(json.dumps({"type": "response.future", "ready": True}))
        assert json.loads(socket.recv(timeout=5)) == {"type": "response.create", "input": "restored context"}
        socket.send(json.dumps(response_event("completed", id="resp_restored")))

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            "sync", url, connection_options={"on_reconnecting": reconnect, "initial_delay": 0, "max_retries": 1}
        ) as driver:
            session = driver.session
            try:
                with pytest.raises(RuntimeError, match="reconnecting"):
                    await driver.call(session.default, "send", {"type": "response.create", "tools": tools()})
            finally:
                continue_recovery.set()
            assert (await driver.call(session.default, "recv")).ready is True
            await driver.call(session.default, "send", {"type": "response.create", "input": "restored context"})
            assert (await driver.call(session.default, "get_final_response")).id == "resp_restored"


@pytest.mark.parametrize("recover_before_check", [False, True])
async def test_sync_recovery_before_send_preparation_preserves_lane(
    monkeypatch: pytest.MonkeyPatch, recover_before_check: bool
) -> None:
    disconnect = threading.Event()
    recovered = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") != "fresh":
            assert disconnect.wait(5)
            socket.close(code=1011)
            return
        recovered.set()
        socket.send(json.dumps({"type": "response.future", "ready": True}))
        assert json.loads(socket.recv(timeout=5)) == {"type": "response.create", "input": "restored context"}
        socket.send(json.dumps(response_event("completed", id="resp_restored")))

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            "sync", url, connection_options={"on_reconnecting": reconnect, "initial_delay": 0, "max_retries": 1}
        ) as driver:
            session = driver.session
            previous = session.connection._connection
            check_send = session._check_send

            def check_then_reconnect(state: Any) -> None:
                if not recover_before_check:
                    check_send(state)
                disconnect.set()
                assert recovered.wait(5)
                with session._router.condition:
                    assert session._router.condition.wait_for(
                        lambda: (
                            session.connection._connection is not previous and not session.connection._is_reconnecting
                        ),
                        timeout=5,
                    )
                if recover_before_check:
                    check_send(state)

            monkeypatch.setattr(session, "_check_send", check_then_reconnect)
            with pytest.raises(RuntimeError, match="restore state"):
                await driver.call(session.default, "send", {"type": "response.create", "input": "must not migrate"})
            monkeypatch.setattr(session, "_check_send", check_send)
            assert (await driver.call(session.default, "recv")).ready is True
            await driver.call(session.default, "send", {"type": "response.create", "input": "restored context"})
            assert (await driver.call(session.default, "get_final_response")).id == "resp_restored"


async def test_sync_recovery_cannot_replace_socket_during_send_preparation(monkeypatch: pytest.MonkeyPatch) -> None:
    disconnect = threading.Event()
    replacement_waiting = threading.Event()
    replacement_blocked = threading.Event()
    recovered = threading.Event()

    def reconnect(_event: ReconnectingEvent) -> ReconnectingOverrides:
        return {"extra_headers": {"X-Recovery": "fresh"}}

    def script(socket: ServerConnection) -> None:
        assert socket.request is not None
        if socket.request.headers.get("X-Recovery") != "fresh":
            assert disconnect.wait(5)
            socket.close(code=1011)
            return
        socket.send(json.dumps({"type": "response.future", "ready": True}))
        # A send prepared on the retired socket must not migrate or be replayed.

    with script_server(script, expected_connections=2) as url:
        async with session_for(
            "sync", url, connection_options={"on_reconnecting": reconnect, "initial_delay": 0, "max_retries": 1}
        ) as driver:
            session = driver.session
            connection_lock = session.connection._connection_lock
            prepare = session._router.prepare
            reconnected = session._router.reconnected
            send = session.connection._connection.send

            class ObservedLock:
                def __enter__(self) -> None:
                    if threading.current_thread() is session._thread:
                        acquired = connection_lock.acquire(blocking=False)
                        if not acquired:
                            replacement_blocked.set()
                        replacement_waiting.set()
                        if acquired:
                            return
                    connection_lock.acquire()

                def __exit__(self, *_args: object) -> None:
                    connection_lock.release()

            def prepare_during_recovery(
                state: Any, create_buffer_ids: frozenset[str] | None, is_buffer_command: bool
            ) -> None:
                disconnect.set()
                assert replacement_waiting.wait(5)
                assert replacement_blocked.is_set()
                prepare(state, create_buffer_ids, is_buffer_command)

            def observe_recovery(connection: object) -> None:
                reconnected(connection)
                recovered.set()

            def send_after_recovery(data: str) -> None:
                assert recovered.wait(5)
                send(data)

            monkeypatch.setattr(session.connection, "_connection_lock", ObservedLock())
            monkeypatch.setattr(session._router, "prepare", prepare_during_recovery)
            monkeypatch.setattr(session._router, "reconnected", observe_recovery)
            monkeypatch.setattr(session.connection._connection, "send", send_after_recovery)
            with pytest.raises(ConnectionClosedError):
                await driver.call(session.default, "send", {"type": "response.create", "input": "must not migrate"})
            monkeypatch.setattr(session._router, "prepare", prepare)
            assert (await driver.call(session.default, "recv")).ready is True
            # Once preparation finishes, a failed write retains the existing
            # uncertain-delivery contract instead of permitting a duplicate.
            with pytest.raises(RuntimeError, match="Consume the current response"):
                await driver.call(session.default, "send", {"type": "response.create"})
            session.default.close()
            with pytest.raises(ValueError, match="already registered"):
                session.lane()
