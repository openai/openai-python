# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["ResponseVideoMetadataCallInput"]


class ResponseVideoMetadataCallInput(BaseModel):
    """A request to return the source video's metadata."""

    id: str

    call_id: str

    execution: Literal["client", "server"]

    type: Literal["video_metadata_call"]

    file_id: Optional[str] = None
    """The uploaded video file ID for server execution, 1 to 64 UTF-8 bytes."""

    video_id: Optional[str] = None
    """The client video ID, 1 to 64 UTF-8 bytes."""
