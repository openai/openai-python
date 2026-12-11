# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional

from ..._models import BaseModel

__all__ = ["BetaResponseVideoMetadata"]


class BetaResponseVideoMetadata(BaseModel):
    """Properties of the source video."""

    duration_seconds: float

    has_audio: bool

    height: int

    width: int

    source_fps: Optional[float] = None
