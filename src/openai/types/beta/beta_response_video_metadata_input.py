# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional

from ..._models import BaseModel

__all__ = ["BetaResponseVideoMetadataInput"]


class BetaResponseVideoMetadataInput(BaseModel):
    """Properties of the source video."""

    duration_seconds: float

    has_audio: bool

    height: int

    width: int

    source_fps: Optional[float] = None
    """The source frame rate. Required for client-executed metadata calls."""
