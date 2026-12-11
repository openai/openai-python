from __future__ import annotations

import io
import json
import wave
import base64
from pathlib import Path
from unittest.mock import patch

import httpx2
import pytest

from openai import OpenAI
from openai._compat import model_parse
from openai.types.responses import ResponseVideoReadCall

from . import ask_video
from .media import LocalVideo

METADATA = {"width": 32, "height": 32, "duration_seconds": 1.0, "source_fps": 2.0, "has_audio": True}
READ = {
    "id": "read",
    "type": "video_read_call",
    "execution": "client",
    "video_id": "clip",
    "call_id": "call_2",
    "status": "completed",
    "start_seconds": 0,
    "end_seconds": 1,
    "modalities": ["frames", "audio"],
    "frames": {"fps": 2, "size": {"width": 8, "height": 8}},
}


READ_WITHOUT_EXECUTION = {key: value for key, value in READ.items() if key != "execution"}


@pytest.mark.parametrize(
    ("read_call", "error"),
    [
        (READ, None),
        (READ_WITHOUT_EXECUTION, None),
        ({**READ, "video_id": "unknown"}, "unknown video reference"),
        ({**READ_WITHOUT_EXECUTION, "video_id": "unknown"}, "unknown video reference"),
        ({**READ, "execution": "server"}, "unknown video reference"),
        ({**READ, "file_id": "file-other"}, "unknown video reference"),
        ({**READ_WITHOUT_EXECUTION, "file_id": "file-other"}, "unknown video reference"),
        ({**READ_WITHOUT_EXECUTION, "status": "in_progress"}, "incomplete"),
    ],
)
def test_stateless_video_calls(read_call: dict[str, object], error: str | None) -> None:
    metadata_call = {
        "id": "meta",
        "type": "video_metadata_call",
        "execution": "client",
        "video_id": "clip",
        "call_id": "call_1",
    }
    reasoning = {"id": "rs_1", "type": "reasoning", "summary": [], "encrypted_content": "synthetic"}
    replies = iter(
        [
            [reasoning, metadata_call],
            [read_call],
            [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Done"}]}],
        ]
    )
    requests = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        assert "local-name.mp4" not in request.content.decode()
        assert body["tools"] == [{"type": "video_read", "execution": "client"}]
        assert body["store"] is False
        requests.append(body["input"])
        return httpx2.Response(200, json={"status": "completed", "output": next(replies)})

    transport = httpx2.MockTransport(respond)
    with (
        OpenAI(api_key="test-key", http_client=httpx2.Client(transport=transport)) as client,
        patch(f"{__package__}.LocalVideo") as source,
    ):
        source.return_value.metadata = METADATA
        source.return_value.read.return_value = "Try a shorter interval."
        if error is not None:
            with pytest.raises(ValueError, match=error):
                ask_video(client, "local-name.mp4", "What changes?", model="test-model")
            source.return_value.read.assert_not_called()
            return
        assert ask_video(client, "local-name.mp4", "What changes?", model="test-model") == "Done"

    assert requests[0][0]["content"][1] == {"type": "input_video_reference", "execution": "client", "video_id": "clip"}
    assert requests[1] == [
        *requests[0],
        reasoning,
        metadata_call,
        {
            "type": "video_metadata_call_output",
            "execution": "client",
            "call_id": "call_1",
            "output": METADATA,
        },
    ]
    assert requests[2] == [
        *requests[1],
        {**read_call, "execution": "client"},
        {
            "type": "video_read_call_output",
            "execution": "client",
            "call_id": "call_2",
            "status": "completed",
            "output": "Try a shorter interval.",
        },
    ]


def test_answer_after_twelve_video_reads() -> None:
    reads = iter(range(1, 13))

    def respond(request: httpx2.Request) -> httpx2.Response:
        index = next(reads, None)
        if index is not None:
            item = {**READ, "id": f"read_{index}", "call_id": f"call_{index}"}
        else:
            history = json.loads(request.content)["input"]
            outputs = [item for item in history if item.get("type") == "video_read_call_output"]
            assert [output["call_id"] for output in outputs] == [f"call_{i}" for i in range(1, 13)]
            item = {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Done"}]}
        return httpx2.Response(200, json={"status": "completed", "output": [item]})

    with (
        OpenAI(api_key="test-key", http_client=httpx2.Client(transport=httpx2.MockTransport(respond))) as client,
        patch(f"{__package__}.LocalVideo") as source,
    ):
        source.return_value.read.return_value = "Try a shorter interval."
        assert ask_video(client, "local-name.mp4", "What changes?", model="test-model") == "Done"
        assert source.return_value.read.call_count == 12


def test_decode_local_media(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    av = pytest.importorskip("av")
    from PIL import Image

    path = tmp_path / "synthetic.mkv"
    with av.open(str(path), "w") as container:
        video = container.add_stream("ffv1", rate=2)
        video.width = video.height = 32
        audio = container.add_stream("pcm_s16le", rate=24000)
        audio.layout = "mono"
        for color in ("red", "blue"):
            frame = av.VideoFrame.from_image(Image.new("RGB", (32, 32), color))
            container.mux(video.encode(frame))
        container.mux(video.encode())
        sound = av.AudioFrame(format="s16", layout="mono", samples=24000)
        sound.sample_rate = 24000
        sound.planes[0].update(b"\x01\x00" * 24000)
        container.mux(audio.encode(sound))
        container.mux(audio.encode())

    source = LocalVideo(path)
    assert "without a sandbox" in caplog.text
    assert source.metadata == METADATA
    call = model_parse(ResponseVideoReadCall, READ)
    result = source.read(call)
    assert not isinstance(result, str)
    frames = list(result["frames"])
    assert [f["timestamp_seconds"] for f in frames] == [0, 0.5]
    with Image.open(io.BytesIO(base64.b64decode(frames[0]["image_url"].split(",")[1]))) as image:
        assert image.size == (8, 8)
    assert result["audio"]["start_seconds"] == 0
    with wave.open(io.BytesIO(base64.b64decode(result["audio"]["audio_url"].split(",")[1]))) as wav:
        assert wav.getframerate() == wav.getnframes() == 24000
        assert wav.readframes(1) == b"\x01\x00"

    call.start_seconds = -1
    assert isinstance(source.read(call), str)
    call.start_seconds = 0
    with patch.object(source, "_open", side_effect=OSError(str(path))):
        assert source.read(call) == "The decoder could not read this interval."


def test_large_audio_and_frames(tmp_path: Path) -> None:
    av = pytest.importorskip("av")
    from random import Random

    from PIL import Image

    # Repeating a textured image compresses well in the source, but each JPEG is independent.
    image = Image.frombytes("RGB", (640, 640), Random(0).randbytes(640 * 640 * 3))
    path = tmp_path / "synthetic.mkv"
    with av.open(str(path), "w") as container:
        video = container.add_stream("mpeg4", rate=10)
        video.width = video.height = 640
        audio = container.add_stream("pcm_s16le", rate=24000)
        audio.layout = "mono"
        for _ in range(80):
            container.mux(video.encode(av.VideoFrame.from_image(image)))
        container.mux(video.encode())
        # Sparse audio keeps the fixture small while allowing a 15-minute read.
        for second in (0, 299, 899):
            sound = av.AudioFrame(format="s16", layout="mono", samples=24000)
            sound.sample_rate = 24000
            sound.pts = second * 24000
            sound.planes[0].update(b"\x01\x00" * 24000)
            container.mux(audio.encode(sound))
        container.mux(audio.encode())

    source = LocalVideo(path)
    call = model_parse(
        ResponseVideoReadCall, {**READ, "end_seconds": 8, "modalities": ["frames"], "frames": {"fps": 10}}
    )
    result = source.read(call)
    assert not isinstance(result, str)
    assert sum(len(f["image_url"]) for f in result["frames"]) > 16 * 1024 * 1024
    del result

    call = model_parse(ResponseVideoReadCall, {**READ, "end_seconds": 300, "modalities": ["audio"], "frames": None})
    result = source.read(call)
    assert not isinstance(result, str)
    url = result["audio"]["audio_url"]
    assert len(url) > 16 * 1024 * 1024
    with wave.open(io.BytesIO(base64.b64decode(url.split(",")[1]))) as wav:
        assert wav.getnframes() == 300 * 24000
        wav.setpos(24000)
        assert wav.readframes(1) == b"\x00\x00"
        wav.setpos(299 * 24000)
        assert wav.readframes(1) == b"\x01\x00"
    assert isinstance(source.read(call, remaining=len(url) - 1), str)

    # This fits the conversation budget but exceeds the limit for one audio URL.
    call = model_parse(ResponseVideoReadCall, {**READ, "end_seconds": 900, "modalities": ["audio"], "frames": None})
    with patch.object(source, "_open", side_effect=AssertionError("oversized audio must not be decoded")):
        result = source.read(call)
    assert isinstance(result, str) and "shorter interval" in result


def _write_video(path: Path, fps: int, frames: list[tuple[int, str]], *, tone: bool = False) -> None:
    av = pytest.importorskip("av")
    from PIL import Image

    with av.open(str(path), "w") as container:
        video = container.add_stream("libx264", rate=fps)
        video.width = video.height = 32
        if tone:
            audio = container.add_stream("aac", rate=44100)
            audio.layout = "mono"
        else:
            video.codec_context.max_b_frames = 0

        for pts, color in frames:
            frame = av.VideoFrame.from_image(Image.new("RGB", (32, 32), color))
            frame.pts = pts
            container.mux(video.encode(frame))
        container.mux(video.encode())

        if tone:
            from math import sin, tau
            from array import array

            samples = array("h", (round(4096 * sin(tau * 440 * i / 44100)) for i in range(4 * 44100)))
            sound = av.AudioFrame(format="s16", layout="mono", samples=len(samples))
            sound.sample_rate = 44100
            sound.pts = 0
            sound.planes[0].update(samples.tobytes())
            container.mux(audio.encode(sound))
            container.mux(audio.encode())


def _frames(source: LocalVideo, start: float, end: float, fps: float) -> list[tuple[float, str]]:
    from PIL import Image

    call = model_parse(
        ResponseVideoReadCall,
        {**READ, "start_seconds": start, "end_seconds": end, "modalities": ["frames"], "frames": {"fps": fps}},
    )
    result = source.read(call)
    assert not isinstance(result, str)
    frames = []
    for frame in result["frames"]:
        with Image.open(io.BytesIO(base64.b64decode(frame["image_url"].split(",")[1]))) as image:
            red, _, blue = image.convert("RGB").tobytes()[:3]
        frames.append((frame["timestamp_seconds"], "red" if red > blue else "blue"))
    return frames


def test_variable_frame_rate(tmp_path: Path) -> None:
    path = tmp_path / "variable.mp4"
    _write_video(path, 10, [(i, "red") for i in [*range(10), 10, 20, 39]])
    source = LocalVideo(path)
    assert source.metadata["source_fps"] == 3.25
    assert _frames(source, 0, 1, 10) == [(i / 10, "red") for i in range(10)]


def test_rounded_timestamps(tmp_path: Path) -> None:
    path = tmp_path / "flash.mkv"
    _write_video(path, 30, [(i, "blue" if i == 1 else "red") for i in range(30)])
    source = LocalVideo(path)
    frames = _frames(source, 0, 1, 30)
    assert len(frames) == 30
    assert frames[1] == (0.033, "blue")
    # Rounding tolerance must not admit the flash or the frame at the exclusive end.
    assert _frames(source, 0.0331, 0.1, 30) == [(0.067, "red")]


@pytest.fixture
def colors(tmp_path: Path) -> Path:
    path = tmp_path / "colors.mp4"
    _write_video(path, 10, [(i, "red" if i < 20 else "blue") for i in range(40)], tone=True)
    return path


def test_mpegts_seek(colors: Path) -> None:
    av = pytest.importorskip("av")
    path = colors.with_suffix(".ts")
    with av.open(str(colors)) as src, av.open(str(path), "w") as dst:
        streams = {s.index: dst.add_stream_from_template(s) for s in src.streams}
        for packet in src.demux():
            if packet.dts is not None:
                packet.stream = streams[packet.stream.index]
                dst.mux(packet)

    source = LocalVideo(path)
    frames = _frames(source, 0, 4, 10)
    assert [color for _, color in frames] == ["red"] * 20 + ["blue"] * 20
    assert _frames(source, 0, 1, 10) == frames[:10]
    assert _frames(source, 0.5, 1, 10) == frames[5:10]
    assert _frames(source, 0, 4, 0.4) == [frames[0], frames[25]]


def test_opening_aac_tone(colors: Path) -> None:
    call = model_parse(ResponseVideoReadCall, {**READ, "end_seconds": 0.020, "modalities": ["audio"], "frames": None})
    result = LocalVideo(colors).read(call)
    assert not isinstance(result, str)
    with wave.open(io.BytesIO(base64.b64decode(result["audio"]["audio_url"].split(",")[1]))) as wav:
        assert wav.getnframes() == 480
        samples = memoryview(wav.readframes(480)).cast("h")
        assert min(samples) < -1000 and max(samples) > 1000
