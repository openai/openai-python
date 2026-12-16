# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union, Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["AudioTranscription"]


class AudioTranscription(BaseModel):
    delay: Optional[Literal["minimal", "low", "medium", "high", "xhigh"]] = None
    """
    Controls how long the model waits before emitting transcription text. Higher
    values can improve transcription accuracy at the cost of latency. Only supported
    with `gpt-realtime-whisper` in GA Realtime sessions.
    """

    keywords: Optional[List[str]] = None
    """Words or phrases to guide transcription of the input audio.

    Supported by `gpt-transcribe` and `gpt-live-transcribe`.
    """

    language: Optional[str] = None
    """An ISO-639-1 language code for models that accept a single hint.

    For `gpt-transcribe` and `gpt-live-transcribe`, use `languages` instead. Do not
    send both fields.
    """

    languages: Optional[List[str]] = None
    """
    Possible languages of the input audio, in
    [ISO-639-1](https://en.wikipedia.org/wiki/List_of_ISO_639-1_codes) format.
    Supported by `gpt-transcribe` and `gpt-live-transcribe`.
    """

    model: Union[
        str,
        Literal[
            "whisper-1",
            "gpt-transcribe",
            "gpt-live-transcribe",
            "gpt-4o-mini-transcribe",
            "gpt-4o-mini-transcribe-2025-12-15",
            "gpt-4o-transcribe",
            "gpt-4o-transcribe-diarize",
            "gpt-realtime-whisper",
        ],
        None,
    ] = None
    """
    Use `gpt-live-transcribe` for
    [live transcription](https://developers.openai.com/api/docs/guides/realtime-transcription).
    This model does not support voice activity detection (VAD). To update a
    transcription session over WebSocket, send `session.update` with `session.type`
    set to `transcription`. Set `session.audio.input.transcription` to the model and
    language configuration and `session.audio.input.turn_detection` to `null`. If
    you omit `turn_detection`, models that support VAD keep the current setting.
    Switching to `gpt-live-transcribe` disables VAD even when you omit the field.
    Use `gpt-transcribe` for committed audio over WebSocket. The legacy Whisper 1
    and GPT-4o transcription models are scheduled to shut down on February 26, 2027.

    Deprecated values:

    - "whisper-1", "gpt-4o-mini-transcribe", "gpt-4o-mini-transcribe-2025-12-15",
      "gpt-4o-transcribe", "gpt-4o-transcribe-diarize": Announced shutdown date:
      2027-02-26. See https://developers.openai.com/api/docs/deprecations for
      details and recommended replacements.
    """

    prompt: Optional[str] = None
    """
    Provide context about the recording, such as its topic or setting, for
    `gpt-live-transcribe` or `gpt-transcribe`. Use `keywords` for specific terms.
    The `gpt-realtime-whisper` model does not support prompts. For legacy
    `whisper-1` requests, supply a
    [list of keywords](https://developers.openai.com/api/docs/guides/speech-to-text#prompting).
    """
