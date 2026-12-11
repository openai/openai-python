# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional

from ..._models import BaseModel

__all__ = ["BetaResponseVideoMedia", "Audio", "Frame"]


class Audio(BaseModel):
    start_seconds: float

    audio_url: Optional[str] = None


class Frame(BaseModel):
    timestamp_seconds: float

    image_url: Optional[str] = None


class BetaResponseVideoMedia(BaseModel):
    """Timestamped frames and audio for a requested video interval."""

    audio: Optional[Audio] = None

    frames: Optional[List[Frame]] = None
