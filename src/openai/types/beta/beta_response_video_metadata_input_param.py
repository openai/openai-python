# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import Required, TypedDict

__all__ = ["BetaResponseVideoMetadataInputParam"]


class BetaResponseVideoMetadataInputParam(TypedDict, total=False):
    """Properties of the source video."""

    duration_seconds: Required[float]

    has_audio: Required[bool]

    height: Required[int]

    width: Required[int]

    source_fps: Optional[float]
    """The source frame rate. Required for client-executed metadata calls."""
