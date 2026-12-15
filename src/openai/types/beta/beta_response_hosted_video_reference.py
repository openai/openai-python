# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseHostedVideoReference", "PromptCacheBreakpoint"]


class PromptCacheBreakpoint(BaseModel):
    """Marks the end of the prompt prefix through this reference, before any reads."""

    mode: Literal["explicit"]
    """The breakpoint mode. Always `explicit`."""

    ttl: Optional[Literal["30m", "12h"]] = None
    """The minimum lifetime of this cache breakpoint. Defaults to the request TTL."""


class BetaResponseHostedVideoReference(BaseModel):
    """An uploaded video the server reads through the Files API."""

    execution: Literal["server"]

    file_id: str
    """The ID of the uploaded video file, 1 to 64 UTF-8 bytes."""

    type: Literal["input_video_reference"]

    prompt_cache_breakpoint: Optional[PromptCacheBreakpoint] = None
    """Marks the end of the prompt prefix through this reference, before any reads."""
