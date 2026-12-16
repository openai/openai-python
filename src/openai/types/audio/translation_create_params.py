# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import Literal, Required, TypedDict

from ..._types import FileTypes
from ..audio_model import AudioModel

__all__ = ["TranslationCreateParams"]


class TranslationCreateParams(TypedDict, total=False):
    file: Required[FileTypes]
    """
    The audio file object (not file name) translate, in one of these formats: flac,
    mp3, mp4, mpeg, mpga, m4a, ogg, wav, or webm. The request must include enough
    format metadata for the file to be identified. We recommend an extension-bearing
    filename and an appropriate content type.
    """

    model: Required[Union[str, AudioModel]]
    """
    This legacy endpoint accepts only `whisper-1` and is scheduled to shut down on
    February 26, 2027. For streaming translation, use `gpt-realtime-translate` on
    `/v1/realtime/translations`.

    Deprecated values:

    - "whisper-1", "gpt-4o-transcribe", "gpt-4o-mini-transcribe",
      "gpt-4o-mini-transcribe-2025-12-15", "gpt-4o-transcribe-diarize": Announced
      shutdown date: 2027-02-26. See
      https://developers.openai.com/api/docs/deprecations for details and
      recommended replacements.
    """

    prompt: str
    """An optional text to guide the model's style or continue a previous audio
    segment.

    The
    [prompt](https://developers.openai.com/api/docs/guides/speech-to-text#prompting)
    should be in English.
    """

    response_format: Literal["json", "text", "srt", "verbose_json", "vtt"]
    """
    The format of the output, in one of these options: `json`, `text`, `srt`,
    `verbose_json`, or `vtt`.
    """

    temperature: float
    """The sampling temperature, between 0 and 1.

    Higher values like 0.8 will make the output more random, while lower values like
    0.2 will make it more focused and deterministic. If set to 0, the model will use
    [log probability](https://en.wikipedia.org/wiki/Log_probability) to
    automatically increase the temperature until certain thresholds are hit.
    """
