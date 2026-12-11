# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import List, Optional
from typing_extensions import Literal, Required, TypedDict

from .response_video_frame_options_param import ResponseVideoFrameOptionsParam

__all__ = ["ResponseVideoReadCallInputParam"]


class ResponseVideoReadCallInputParam(TypedDict, total=False):
    """A request to read an interval of video. Only completed calls can be replayed."""

    id: Required[str]

    call_id: Required[str]

    end_seconds: Required[float]

    execution: Required[Literal["client", "server"]]

    modalities: Required[List[Literal["frames", "audio"]]]

    start_seconds: Required[float]

    status: Required[Literal["completed"]]

    type: Required[Literal["video_read_call"]]

    compression: Optional[float]

    file_id: Optional[str]
    """The uploaded video file ID for server execution, 1 to 64 UTF-8 bytes."""

    frames: Optional[ResponseVideoFrameOptionsParam]
    """Frame sampling, resizing, and crop options for a video read."""

    video_id: Optional[str]
    """The client video ID, 1 to 64 UTF-8 bytes."""
