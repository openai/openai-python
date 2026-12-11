# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import Literal, Required, TypedDict

__all__ = ["ResponseVideoMetadataCallInputParam"]


class ResponseVideoMetadataCallInputParam(TypedDict, total=False):
    """A request to return the source video's metadata."""

    id: Required[str]

    call_id: Required[str]

    execution: Required[Literal["client", "server"]]

    type: Required[Literal["video_metadata_call"]]

    file_id: Optional[str]
    """The uploaded video file ID for server execution, 1 to 64 UTF-8 bytes."""

    video_id: Optional[str]
    """The client video ID, 1 to 64 UTF-8 bytes."""
