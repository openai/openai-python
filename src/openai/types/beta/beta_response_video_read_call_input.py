# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional
from typing_extensions import Literal

from ..._models import BaseModel
from .beta_response_video_frame_options import BetaResponseVideoFrameOptions

__all__ = ["BetaResponseVideoReadCallInput", "Agent"]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseVideoReadCallInput(BaseModel):
    """A request to read an interval of video. Only completed calls can be replayed."""

    id: str

    call_id: str

    end_seconds: float

    execution: Literal["client", "server"]

    modalities: List[Literal["frames", "audio"]]

    start_seconds: float

    status: Literal["completed"]

    type: Literal["video_read_call"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""

    compression: Optional[float] = None

    file_id: Optional[str] = None
    """The uploaded video file ID for server execution, 1 to 64 UTF-8 bytes."""

    frames: Optional[BetaResponseVideoFrameOptions] = None
    """Frame sampling, resizing, and crop options for a video read."""

    video_id: Optional[str] = None
    """The client video ID, 1 to 64 UTF-8 bytes."""
