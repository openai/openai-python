# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseReturnedVideoReference"]


class BetaResponseReturnedVideoReference(BaseModel):
    """A stored video reference with its resolved execution mode and source ID."""

    execution: Literal["client", "server"]

    type: Literal["input_video_reference"]

    file_id: Optional[str] = None
    """The uploaded file ID returned for server execution."""

    video_id: Optional[str] = None
    """The local identifier returned for client execution."""
