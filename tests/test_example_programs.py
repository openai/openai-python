"""Offline regressions for the example behaviors uncovered by live testing."""

from __future__ import annotations

import json
import runpy
from types import SimpleNamespace
from typing import Iterator, AsyncIterator
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx2
import pytest

ROOT = Path(__file__).resolve().parents[1] / "examples"


def test_every_example_directory_has_readme() -> None:
    directories = {
        ROOT,
        *(path.parent for path in ROOT.rglob("*") if path.is_file() and "__pycache__" not in path.parts),
    }
    assert all((directory / "README.md").is_file() for directory in directories)


def test_structured_output_accepts_reasoning_before_message(capsys: pytest.CaptureFixture[str]) -> None:
    parsed = SimpleNamespace(steps=[], final_answer="-29/8")
    response = SimpleNamespace(output=[SimpleNamespace(type="reasoning")], output_parsed=parsed)
    with patch("openai.OpenAI") as constructor:
        constructor.return_value.responses.parse.return_value = response
        runpy.run_path(str(ROOT / "responses/structured_outputs.py"), run_name="__main__")
    assert "answer: -29/8" in capsys.readouterr().out


BACKGROUND = ["background", "background_async", "background_streaming", "background_streaming_async"]
STREAMS = [*BACKGROUND, "streaming", "streaming_tools", "multi_agent_streaming"]
Event = dict[str, object]


def lifecycle(kind: str, cursor: int | None, response_id: str = "resp_fake", /, **fields: object) -> Event:
    # Deliberately omit status. An explicit completion can still be valid.
    message = {
        "type": "message",
        "id": "msg_fake",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "output_text", "text": '{"steps":[],"final_answer":"-29/8"}', "annotations": []}],
    }
    return {
        "type": "response." + kind,
        "sequence_number": cursor,
        "response": {"id": response_id, "output": [message] if kind == "completed" else [], **fields},
    }


class EventStream(httpx2.SyncByteStream, httpx2.AsyncByteStream):
    def __init__(self, events: list[Event], disconnect: bool) -> None:
        self.events = events
        self.disconnect = disconnect
        self.closed = False

    def __iter__(self) -> Iterator[bytes]:
        for event in self.events:
            yield f"data: {json.dumps(event)}\n\n".encode()
        if self.disconnect:
            raise httpx2.ReadError("Socket closed after the terminal event")

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for chunk in self:
            yield chunk

    def close(self) -> None:
        self.closed = True

    async def aclose(self) -> None:
        self.close()


def run_stream(
    program: str,
    first: list[Event] | int,
    resumed: list[Event] | None = None,
    *,
    cursor: int = 0,
    disconnect: bool = False,
) -> None:
    requests: list[str] = []
    streams: list[EventStream] = []

    def send(_transport: object, request: httpx2.Request) -> httpx2.Response:
        requests.append(request.method)
        events = first
        if request.method == "GET":
            assert request.url.path == "/v1/responses/resp_fake"
            assert resumed is not None
            # The parsed stream helper rebuilds state from the full history and filters locally.
            if "streaming" not in program:
                assert request.url.params["starting_after"] == str(cursor)
            events = resumed
        if isinstance(events, int):
            return httpx2.Response(events, headers={"Retry-After": "0.001"}, json={"error": {"message": "synthetic"}})
        stream = EventStream(events, disconnect and (resumed is None or request.method == "GET"))
        streams.append(stream)
        return httpx2.Response(200, headers={"Content-Type": "text/event-stream"}, stream=stream)

    async def send_async(transport: object, request: httpx2.Request) -> httpx2.Response:
        return send(transport, request)

    with (
        patch.dict("os.environ", OPENAI_API_KEY="synthetic-key", OPENAI_BASE_URL="https://example.invalid/v1"),
        patch.object(httpx2.HTTPTransport, "handle_request", send),
        patch.object(httpx2.AsyncHTTPTransport, "handle_async_request", send_async),
    ):
        try:
            runpy.run_path(str(ROOT / "responses" / f"{program}.py"), run_name="__main__")
        finally:
            assert requests == (["POST"] if resumed is None else ["POST", "GET"])
            assert all(stream.closed for stream in streams)


@pytest.mark.parametrize("program", STREAMS)
def test_stream_examples_send_once_and_stop_at_completion(program: str, capsys: pytest.CaptureFixture[str]) -> None:
    from openai import InternalServerError

    with pytest.raises(InternalServerError):
        run_stream(program, 503)
    run_stream(program, [lifecycle("created", 0), lifecycle("completed", 1)], disconnect=True)
    if program in BACKGROUND:
        assert "-29/8" in capsys.readouterr().out


@pytest.mark.parametrize("program", STREAMS)
@pytest.mark.parametrize("terminal", ["response.failed", "response.incomplete", "error", None])
def test_stream_examples_reject_failure_or_missing_completion(program: str, terminal: str | None) -> None:
    events: list[Event] = [lifecycle("created", 0)]
    if terminal:
        events.append({"type": terminal, "sequence_number": 1, "response": {"id": "resp_fake", "output": []}})
    with pytest.raises(RuntimeError):
        run_stream(program, events, [] if terminal is None and program in BACKGROUND else None)


@pytest.mark.parametrize("program", STREAMS)
@pytest.mark.parametrize(
    "details",
    [
        {"status": "incomplete"},
        {"error": {"code": "server_error"}},
        {"incomplete_details": {"reason": "max_output_tokens"}},
    ],
)
def test_completion_cannot_hide_a_failure(program: str, details: Event) -> None:
    with pytest.raises(RuntimeError):
        run_stream(program, [lifecycle("created", 0), lifecycle("completed", 1, **details)])


@pytest.mark.parametrize("program", BACKGROUND)
@pytest.mark.parametrize("cursor", [0, 3, 10])
def test_background_resumes_after_the_last_event(program: str, cursor: int, capsys: pytest.CaptureFixture[str]) -> None:
    events = [lifecycle("created", 0)]
    if cursor:
        events.append(lifecycle("in_progress", cursor))
    history = events[:] if "streaming" in program else []
    run_stream(program, events, [*history, lifecycle("completed", cursor + 1)], cursor=cursor, disconnect=True)
    assert "-29/8" in capsys.readouterr().out


@pytest.mark.parametrize("program", BACKGROUND)
@pytest.mark.parametrize("resume", [False, True])
@pytest.mark.parametrize("case", ["empty", "missing", "refusal", "mixed"])
def test_background_requires_an_answer(
    program: str, resume: bool, case: str, capsys: pytest.CaptureFixture[str]
) -> None:
    created = lifecycle("created", 0)
    content: list[Event] = [{"type": "refusal", "refusal": "private refusal"}]
    if case == "mixed":
        content.insert(
            0, {"type": "output_text", "text": '{"steps":[],"final_answer":"private answer"}', "annotations": []}
        )
    message = {"type": "message", "id": "msg_fake", "role": "assistant", "status": "completed", "content": content}
    output = [] if case == "empty" else [message]
    completed = lifecycle("completed", 1, output=None if case == "missing" else output)
    with pytest.raises(RuntimeError, match="refused or returned no answer"):
        if resume:
            history = [created] if "streaming" in program else []
            run_stream(program, [created], [*history, completed])
        else:
            run_stream(program, [created, completed])
    captured = capsys.readouterr()
    assert captured.out == ("Resuming the background response.\n" if resume else "")
    assert not captured.err


@pytest.mark.parametrize("program", ["streaming_tools", "multi_agent_streaming"])
@pytest.mark.parametrize("tool_call", [False, True])
def test_completion_can_succeed_without_text(program: str, tool_call: bool) -> None:
    args = '{"table_name":"orders","columns":["id"],"conditions":[],"order_by":"asc"}'
    call = {"type": "function_call", "id": "fc_fake", "name": "Query", "call_id": "call_fake", "arguments": args}
    run_stream(program, [lifecycle("created", 0), lifecycle("completed", 1, output=[call] if tool_call else [])])


@pytest.mark.parametrize("program", BACKGROUND)
@pytest.mark.parametrize("case", ["wrong_id", "stale", "missing", "backwards"])
def test_background_never_publishes_unconfirmed_output(
    program: str, case: str, capsys: pytest.CaptureFixture[str]
) -> None:
    first = [lifecycle("created", 0)]
    if case in ("missing", "backwards"):
        first.append(lifecycle("in_progress", None if case == "missing" else 0))
        with pytest.raises(RuntimeError):
            run_stream(program, first)
    else:
        rid = "resp_other" if case == "wrong_id" else "resp_fake"
        history = [lifecycle("created", 0, rid)] if "streaming" in program else []
        if case == "wrong_id":
            history.extend(
                [
                    {
                        "type": "response.output_item.added",
                        "sequence_number": 1,
                        "output_index": 0,
                        "item": {
                            "type": "message",
                            "id": "msg_fake",
                            "role": "assistant",
                            "status": "in_progress",
                            "content": [{"type": "output_text", "text": "", "annotations": []}],
                        },
                    },
                    {
                        "type": "response.output_text.delta",
                        "sequence_number": 2,
                        "item_id": "msg_fake",
                        "output_index": 0,
                        "content_index": 0,
                        "delta": "unverified-text",
                        "logprobs": [],
                    },
                ]
            )
        with pytest.raises(RuntimeError):
            run_stream(program, first, [*history, lifecycle("completed", 0 if case == "stale" else 3, rid)])
    out = capsys.readouterr().out
    assert "-29/8" not in out and "unverified-text" not in out


def test_first_coordinator_terminal_event_wins() -> None:
    child = dict(lifecycle("completed", 1, "resp_child"), agent={"agent_name": "/root/child"})
    root = dict(lifecycle("completed", 3), agent={"agent_name": "/root"})
    run_stream("multi_agent_streaming", [lifecycle("created", 0), child, root], disconnect=True)
    with pytest.raises(RuntimeError):
        run_stream("multi_agent_streaming", [lifecycle("created", 0), child])
    with pytest.raises(RuntimeError):
        run_stream("multi_agent_streaming", [lifecycle("created", 0), child, lifecycle("failed", 2), root])


def test_image_stream_failure_is_not_reported_as_success() -> None:
    with patch("openai.OpenAI") as constructor:
        constructor.return_value.images.generate.side_effect = RuntimeError("synthetic failure")
        with pytest.raises(RuntimeError, match="synthetic failure"):
            runpy.run_path(str(ROOT / "image_stream.py"), run_name="__main__")


def test_image_stream_requires_completed_image() -> None:
    with patch("openai.OpenAI") as constructor:
        constructor.return_value.images.generate.return_value = iter([])
        with pytest.raises(RuntimeError, match="before the final image"):
            runpy.run_path(str(ROOT / "image_stream.py"), run_name="__main__")


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome", ["completed", "failed", "closed", "error"])
async def test_speech_writes_pcm_and_rejects_incomplete_responses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], outcome: str
) -> None:
    import wave
    import base64
    from unittest.mock import AsyncMock

    pcm = b"\x01\x00" * 2400
    events = [SimpleNamespace(type="response.output_audio.delta", delta=base64.b64encode(pcm).decode())]
    if outcome == "error":
        events.append(SimpleNamespace(type="error"))
    elif outcome != "closed":
        events.append(SimpleNamespace(type="response.done", response=SimpleNamespace(status=outcome)))
    connection = MagicMock()
    connection.session.update = AsyncMock()
    connection.conversation.item.create = AsyncMock()
    connection.response.create = AsyncMock()
    connection.__aiter__.return_value = events
    path = tmp_path / "speech.wav"
    with patch("openai.AsyncOpenAI") as constructor:
        client = constructor.return_value.__aenter__.return_value
        client.realtime.connect = MagicMock()
        client.realtime.connect.return_value.__aenter__.return_value = connection
        speak = runpy.run_path(str(ROOT / "realtime/speech.py"))["speak"]
        if outcome == "completed":
            await speak("Synthetic speech", path)
            with wave.open(str(path)) as audio:
                assert (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) == (1, 2, 24000)
                assert audio.readframes(audio.getnframes()) == pcm
            assert "Saved AI-generated speech" in capsys.readouterr().out
        else:
            with pytest.raises(RuntimeError):
                await speak("Synthetic speech", path)
            assert "Saved" not in capsys.readouterr().out
        client.realtime.connect.return_value.__aexit__.assert_awaited_once()
        constructor.return_value.__aexit__.assert_awaited_once()
