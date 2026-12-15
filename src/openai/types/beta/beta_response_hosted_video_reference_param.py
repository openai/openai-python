# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseHostedVideoReferenceParam", "PromptCacheBreakpoint"]


class PromptCacheBreakpoint(TypedDict, total=False):
    """Marks the end of the prompt prefix through this reference, before any reads."""

    mode: Required[Literal["explicit"]]
    """The breakpoint mode. Always `explicit`."""

    ttl: Literal["30m", "12h"]
    """The minimum lifetime of this cache breakpoint. Defaults to the request TTL."""


class BetaResponseHostedVideoReferenceParam(TypedDict, total=False):
    """An uploaded video the server reads through the Files API."""

    execution: Required[Literal["server"]]

    file_id: Required[str]
    """The ID of the uploaded video file, 1 to 64 UTF-8 bytes."""

    type: Required[Literal["input_video_reference"]]

    prompt_cache_breakpoint: Optional[PromptCacheBreakpoint]
    """Marks the end of the prompt prefix through this reference, before any reads."""
