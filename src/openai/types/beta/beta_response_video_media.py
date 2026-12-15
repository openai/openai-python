# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseVideoMedia", "Audio", "Frame", "PromptCacheBreakpoint"]


class Audio(BaseModel):
    start_seconds: float

    audio_url: Optional[str] = None


class Frame(BaseModel):
    timestamp_seconds: float

    image_url: Optional[str] = None


class PromptCacheBreakpoint(BaseModel):
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """

    mode: Literal["explicit"]
    """The breakpoint mode. Always `explicit`."""

    ttl: Optional[Literal["30m", "12h"]] = None
    """The minimum lifetime of this cache breakpoint. Defaults to the request TTL."""


class BetaResponseVideoMedia(BaseModel):
    """Timestamped frames and audio for a requested video interval."""

    audio: Optional[Audio] = None

    frames: Optional[List[Frame]] = None

    prompt_cache_breakpoint: Optional[PromptCacheBreakpoint] = None
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's
    `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """
