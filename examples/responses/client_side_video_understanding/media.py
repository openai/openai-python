"""Decode requested intervals of a trusted local file with PyAV and Pillow."""

from __future__ import annotations

import io
import math
import wave
import base64
import logging
from pathlib import Path
from fractions import Fraction
from itertools import chain
from contextlib import ExitStack, closing
from collections.abc import Generator

try:
    import av
    from PIL import Image
    from av.stream import Disposition
except ImportError:
    MEDIA_AVAILABLE = False
else:
    MEDIA_AVAILABLE = True

from openai.types.responses import (
    ResponseVideoReadCall,
    ResponseVideoFrameOptions,
    ResponseVideoMediaInputParam,
    ResponseVideoMetadataInputParam,
)
from openai.types.responses.response_video_media_input_param import Frame

logger = logging.getLogger(__name__)
# See ResponseVideoReadToolParam and ResponseVideoMediaInputParam in the SDK.
MAX_INLINE_BYTES = 512 * 1024 * 1024 - 1
MAX_VIDEO_FRAMES = 16_384
MAX_JPEG_BYTES = 50 * 1024 * 1024
MAX_AUDIO_URL_BYTES = 50 * 1024 * 1024
TOO_LARGE = "This read would exceed the inline media limit. Try a shorter interval or smaller frames."
AUDIO_RATE = 24_000


class MediaReadError(ValueError):
    """A diagnostic safe to send back to the model."""


def _data_url(mime: str, data: bytes) -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def _time(frame: av.VideoFrame | av.AudioFrame) -> Fraction:
    if frame.pts is None or frame.time_base is None:
        raise MediaReadError("The decoder could not identify the source timestamp.")
    return frame.pts * frame.time_base


class LocalVideo:
    def __init__(self, path: str | Path) -> None:
        if not MEDIA_AVAILABLE:
            raise RuntimeError("Install PyAV and Pillow with python -m pip install av Pillow.")
        self.path = Path(path).resolve()
        if not self.path.is_file():
            raise ValueError("Choose an existing local video file.")

        logger.warning("Parsing video without a sandbox. Only open media you trust.")
        try:
            with self._open() as container:
                videos = [s for s in container.streams.video if not s.disposition & Disposition.attached_pic]
                if not videos:
                    raise MediaReadError("The file has no video stream.")
                video = next((s for s in videos if s.disposition & Disposition.default), videos[0])
                audio = container.streams.audio
                self.video_index = video.index
                self.audio_index = (
                    next((s for s in audio if s.disposition & Disposition.default), audio[0]).index if audio else None
                )
                self.origin = Fraction(container.start_time or 0, av.time_base)
                duration = (container.duration or 0) / av.time_base
                if not duration and video.duration and video.time_base:
                    duration = float(video.duration * video.time_base)
                rate = float(video.average_rate or video.guessed_rate or video.base_rate or 0)
                if duration <= 0 or rate <= 0:
                    raise MediaReadError("The file needs a duration and a measurable frame rate.")
                first = next(container.decode(video), None)
                if first is None:
                    raise MediaReadError("The file has no decodable video frames.")
                self.rotation = first.rotation % 360
                if self.rotation not in (0, 90, 180, 270):
                    raise MediaReadError("Only right-angle display rotations are supported.")
                self.unrotated = (max(1, round(first.width * (video.sample_aspect_ratio or 1))), first.height)
                width, height = self.unrotated if self.rotation % 180 == 0 else self.unrotated[::-1]
                self.metadata: ResponseVideoMetadataInputParam = {
                    "duration_seconds": duration,
                    "width": width,
                    "height": height,
                    "source_fps": rate,
                    "has_audio": bool(audio),
                }
        except av.FFmpegError:
            raise ValueError("Cannot decode this file. Try a trusted MP4 with H.264 video.") from None

    def _open(self):
        return av.open(
            str(self.path),
            options={
                "protocol_whitelist": "file",
                "format_whitelist": "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,ogg",
            },
        )

    def read(
        self, call: ResponseVideoReadCall, remaining: int = MAX_INLINE_BYTES
    ) -> ResponseVideoMediaInputParam | str:
        start, end = call.start_seconds, call.end_seconds
        if start is None or end is None or not math.isfinite(start) or not math.isfinite(end):
            return "Specify a finite start and end time."
        end = min(end, self.metadata["duration_seconds"])
        if not 0 <= start < end:
            return "Choose a nonempty interval inside the video."
        modes = call.modalities
        if not modes or set(modes) - {"frames", "audio"} or ("frames" in modes) != (call.frames is not None):
            return "Invalid modalities or frame options."

        output: ResponseVideoMediaInputParam = {}
        try:
            if call.frames is not None:
                frames = self._read_frames(start, end, call.frames, remaining)
                if not frames:
                    return "No frame falls inside this interval. Try a wider interval."
                output["frames"] = frames
                remaining -= sum(len(frame["image_url"]) for frame in frames)
            if "audio" in modes and self.audio_index is not None:
                output["audio"] = {"start_seconds": start, "audio_url": self._read_audio(start, end, remaining)}
            return output or "This video has no audio track."
        except MediaReadError as error:
            return str(error)
        except (av.FFmpegError, OSError, ValueError):
            # Decoder errors can include private paths and file contents.
            return "The decoder could not read this interval."

    def _read_frames(self, start: float, end: float, options: ResponseVideoFrameOptions, remaining: int) -> list[Frame]:
        if not math.isfinite(options.fps) or options.fps <= 0:
            raise MediaReadError("Choose a positive frame rate.")

        width, height = self.metadata["width"], self.metadata["height"]
        crop = options.crop
        x, y, w, h = (crop.x, crop.y, crop.width, crop.height) if crop else (0, 0, width, height)
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > width or y + h > height:
            raise MediaReadError("Choose a crop inside the display dimensions.")
        size = (options.size.width, options.size.height) if options.size else (w, h)
        if min(size) <= 0:
            raise MediaReadError("Choose positive frame dimensions.")
        if Image.MAX_IMAGE_PIXELS is not None and math.prod(size) > 2 * Image.MAX_IMAGE_PIXELS:
            raise MediaReadError("The requested dimensions exceed Pillow's image safety limit.")
        box = (x, y, x + w, y + h)
        frames: list[Frame] = []
        with closing(self._sample_frames(start, end, options.fps)) as samples:
            for stamp, picture in samples:
                if len(frames) >= MAX_VIDEO_FRAMES:
                    raise MediaReadError("The read exceeds 16,384 frames. Try a shorter interval or lower frame rate.")
                image = picture.to_image()
                if image.size != self.unrotated:
                    image = image.resize(self.unrotated, Image.Resampling.BILINEAR)
                if self.rotation:
                    image = image.rotate(self.rotation, expand=True)
                image = image.crop(box)
                if image.size != size:
                    image = image.resize(size, Image.Resampling.LANCZOS)
                jpeg = io.BytesIO()
                image.save(jpeg, format="JPEG", quality=80)
                if jpeg.tell() > MAX_JPEG_BYTES:
                    raise MediaReadError("An image exceeds 50 MiB. Try smaller frames.")
                url = _data_url("image/jpeg", jpeg.getvalue())
                remaining -= len(url)
                if remaining < 0:
                    raise MediaReadError(TOO_LARGE)
                frames.append({"timestamp_seconds": stamp, "image_url": url})
        return frames

    def _sample_frames(
        self, start: float, end: float, fps: float
    ) -> Generator[tuple[float, av.VideoFrame], None, None]:
        # Sample at the requested rate even if the whole-file average is lower.
        rate = Fraction(str(fps))
        begin, stop = Fraction(str(start)), Fraction(str(end))
        with ExitStack() as stack:
            container = stack.enter_context(self._open())
            stream = container.streams[self.video_index]
            decoder = container.decode(stream)
            can_seek = True
            last = -math.inf
            i = 0
            while (target := begin + i / rate) < stop:
                # Start at the beginning without seeking. For sparse reads, jump to a keyframe.
                if can_seek and target > 0 and float(target) - last > 2:
                    container.seek(math.floor((self.origin + target) / stream.time_base), stream=stream)
                    decoder = container.decode(stream)
                    first = next(decoder, None)
                    if first is None or _time(first) > self.origin + target:
                        # MPEG-TS can seek past the target. Reopen and decode sequentially.
                        stack.close()
                        can_seek = False
                        container = stack.enter_context(self._open())
                        stream = container.streams[self.video_index]
                        decoder = container.decode(stream)
                    else:
                        decoder = chain((first,), decoder)
                for picture in decoder:
                    timestamp = _time(picture) - self.origin
                    stamp = float(timestamp)
                    if stamp >= end:
                        return
                    # A rounded timestamp may precede a sampling target by half a stream tick.
                    if stamp < start or stamp <= last or timestamp + stream.time_base / 2 < target:
                        continue
                    yield stamp, picture
                    last = stamp
                    # Jump over targets in gaps without repeating the same source frame.
                    i = max(i + 1, math.floor((timestamp - begin) * rate) + 1)
                    break
                else:
                    break

    def _read_audio(self, start: float, end: float, remaining: int) -> str:
        assert self.audio_index is not None
        samples = round((end - start) * AUDIO_RATE)
        if samples < 300:
            raise MediaReadError("Request at least 12.5 milliseconds of audio.")
        # A PCM WAV has a 44-byte header and two bytes per mono sample.
        url_size = len("data:audio/wav;base64,") + 4 * math.ceil((44 + 2 * samples) / 3)
        if url_size > min(remaining, MAX_AUDIO_URL_BYTES):
            raise MediaReadError(TOO_LARGE)

        recording = io.BytesIO()
        with self._open() as container, wave.open(recording, "wb") as wav:
            wav.setparams((1, 2, AUDIO_RATE, samples, "NONE", ""))

            def pad_to(target: int) -> None:
                while wav.tell() < target:
                    wav.writeframesraw(bytes(2 * min(AUDIO_RATE, target - wav.tell())))

            def write_samples(frame: av.AudioFrame) -> None:
                # Preserve gaps on the source timeline and trim samples outside the interval.
                offset = round((float(_time(frame) - self.origin) - start) * AUDIO_RATE)
                lo, hi = max(wav.tell(), offset), min(samples, offset + frame.samples)
                if hi > lo:
                    pad_to(lo)
                    plane = memoryview(frame.planes[0])
                    wav.writeframesraw(plane[2 * (lo - offset) : 2 * (hi - offset)])

            stream = container.streams[self.audio_index]
            # Seeking to zero can drop AAC priming packets and silence the first samples.
            if start > 0.1:
                container.seek(math.floor((self.origin + start - 0.1) / stream.time_base), stream=stream)
            resampler = av.AudioResampler(format="s16", layout="mono", rate=AUDIO_RATE)
            for frame in container.decode(stream):
                if float(_time(frame) - self.origin) >= end + 0.1:
                    break
                for converted in resampler.resample(frame):
                    write_samples(converted)
            for converted in resampler.resample(None):
                write_samples(converted)
            pad_to(samples)
        return _data_url("audio/wav", recording.getvalue())
