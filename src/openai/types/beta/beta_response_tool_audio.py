# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseToolAudio", "Format", "PromptCacheBreakpoint"]


class Format(BaseModel):
    type: str
    """The source encoding, such as audio/pcm or audio/wav."""

    sample_rate: Optional[int] = None
    """The source sample rate in Hz for raw audio."""


class PromptCacheBreakpoint(BaseModel):
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """

    mode: Literal["explicit"]
    """The breakpoint mode. Always `explicit`."""

    ttl: Optional[Literal["30m", "12h"]] = None
    """The minimum lifetime of this cache breakpoint. Defaults to the request TTL."""


class BetaResponseToolAudio(BaseModel):
    """Each recording has exactly one uploaded file ID or base64 data URL.

    Submit tool audio when creating a response over HTTP or WebSocket (`response.create`), counting input tokens, or compacting. `response.steer` and direct Conversations writes do not support tool audio.
    """

    type: Literal["input_audio"]
    """The type of the input item. Always `input_audio`."""

    audio_url: Optional[str] = None
    """The base64-encoded audio data URL."""

    file_id: Optional[str] = None
    """The ID of the uploaded audio file."""

    format: Optional[Format] = None

    prompt_cache_breakpoint: Optional[PromptCacheBreakpoint] = None
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's
    `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """
