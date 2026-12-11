# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import List, Optional
from typing_extensions import Literal, Required, TypedDict

from .beta_response_video_frame_options_param import BetaResponseVideoFrameOptionsParam

__all__ = ["BetaResponseVideoReadCallInputParam", "Agent"]


class Agent(TypedDict, total=False):
    """The agent that produced this item."""

    agent_name: Required[str]
    """The canonical name of the agent that produced this item."""


class BetaResponseVideoReadCallInputParam(TypedDict, total=False):
    """A request to read an interval of video. Only completed calls can be replayed."""

    id: Required[str]

    call_id: Required[str]

    end_seconds: Required[float]

    execution: Required[Literal["client", "server"]]

    modalities: Required[List[Literal["frames", "audio"]]]

    start_seconds: Required[float]

    status: Required[Literal["completed"]]

    type: Required[Literal["video_read_call"]]

    agent: Optional[Agent]
    """The agent that produced this item."""

    compression: Optional[float]

    file_id: Optional[str]
    """The uploaded video file ID for server execution, 1 to 64 UTF-8 bytes."""

    frames: Optional[BetaResponseVideoFrameOptionsParam]
    """Frame sampling, resizing, and crop options for a video read."""

    video_id: Optional[str]
    """The client video ID, 1 to 64 UTF-8 bytes."""
