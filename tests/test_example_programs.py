"""Offline regressions for the example behaviors uncovered by live testing."""

from __future__ import annotations

import runpy
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import MagicMock, patch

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


def test_background_resumes_actual_short_stream_cursor(capsys: pytest.CaptureFixture[str]) -> None:
    events = [
        SimpleNamespace(type="response.created", response=SimpleNamespace(id="resp_fake"), sequence_number=0),
        SimpleNamespace(type="response.in_progress", sequence_number=3),
    ]
    with patch("openai.OpenAI") as constructor:
        responses = constructor.return_value.responses
        responses.create.return_value.__enter__.return_value = iter(events)
        responses.retrieve.return_value.__enter__.return_value = iter(
            [
                SimpleNamespace(
                    type="response.completed", response=SimpleNamespace(output_text="-29/8"), sequence_number=4
                )
            ]
        )
        runpy.run_path(str(ROOT / "responses/background.py"), run_name="__main__")
        responses.retrieve.assert_called_once_with(response_id="resp_fake", stream=True, starting_after=3)
    assert "-29/8" in capsys.readouterr().out


def test_async_background_resumes_actual_short_stream_cursor(capsys: pytest.CaptureFixture[str]) -> None:
    from unittest.mock import AsyncMock

    stream = MagicMock()
    stream.__aiter__.return_value = [
        SimpleNamespace(type="response.created", response=SimpleNamespace(id="resp_fake"), sequence_number=2)
    ]
    resumed = MagicMock()
    resumed.__aiter__.return_value = [
        SimpleNamespace(type="response.completed", response=SimpleNamespace(output_text="-29/8"), sequence_number=3)
    ]
    with patch("openai.AsyncOpenAI") as constructor:
        responses = constructor.return_value.responses
        responses.create = AsyncMock()
        responses.create.return_value.__aenter__.return_value = stream
        responses.retrieve = AsyncMock()
        responses.retrieve.return_value.__aenter__.return_value = resumed
        runpy.run_path(str(ROOT / "responses/background_async.py"), run_name="__main__")
        responses.retrieve.assert_awaited_once_with(response_id="resp_fake", stream=True, starting_after=2)
    assert "-29/8" in capsys.readouterr().out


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


@pytest.mark.asyncio
async def test_async_parsed_background_awaits_final_response(capsys: pytest.CaptureFixture[str]) -> None:
    from unittest.mock import AsyncMock

    initial = MagicMock()
    initial.__aiter__.return_value = [
        SimpleNamespace(type="response.created", response=SimpleNamespace(id="resp_fake"), sequence_number=2)
    ]
    resumed = MagicMock()
    resumed.__aiter__.return_value = []
    resumed.get_final_response = AsyncMock(return_value=SimpleNamespace(output_parsed="-29/8"))
    first, second = MagicMock(), MagicMock()
    first.__aenter__.return_value = initial
    second.__aenter__.return_value = resumed
    with patch("openai.AsyncOpenAI") as constructor:
        responses = constructor.return_value.responses
        responses.stream.side_effect = [first, second]
        main = runpy.run_path(str(ROOT / "responses/background_streaming_async.py"))["main"]
        await main()
        resumed.get_final_response.assert_awaited_once()
        assert responses.stream.call_args.kwargs["starting_after"] == 2
    assert "-29/8" in capsys.readouterr().out
