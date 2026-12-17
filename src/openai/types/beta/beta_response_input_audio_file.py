# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel
from .beta_response_input_audio_format import BetaResponseInputAudioFormat

__all__ = ["BetaResponseInputAudioFile", "PromptCacheBreakpoint"]


class PromptCacheBreakpoint(BaseModel):
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """

    mode: Literal["explicit"]
    """The breakpoint mode. Always `explicit`."""

    ttl: Optional[Literal["30m", "12h"]] = None
    """The minimum lifetime of this cache breakpoint. Defaults to the request TTL."""


class BetaResponseInputAudioFile(BaseModel):
    """Audio in a user message or tool result, supplied through the Files API.

    The uploaded file must be at most 100 MiB and the complete clip at most 20 minutes. Use a .wav, .mp3, .m4a, .webm, .ogg, or .pcm filename extension. Container formats may omit `format`; raw PCM requires it.
    """

    file_id: str
    """The ID of an uploaded audio file."""

    type: Literal["input_audio"]
    """The type of the input item. Always `input_audio`."""

    format: Optional[BetaResponseInputAudioFormat] = None
    """Audio format.

    For WAV, MP3, M4A, WebM, and Ogg, omit `sample_rate`. For raw PCM, use
    `audio/pcm` with an integer `sample_rate` from 8,000 to 48,000 Hz. Raw PCM must
    be mono, signed 16-bit little-endian.
    """

    prompt_cache_breakpoint: Optional[PromptCacheBreakpoint] = None
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's
    `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """
