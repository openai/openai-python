# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional
from typing_extensions import Literal

from ..._models import BaseModel
from .beta_response_video_frame_options import BetaResponseVideoFrameOptions

__all__ = ["BetaResponseVideoReadCall", "Agent"]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseVideoReadCall(BaseModel):
    """A request to read an interval of video."""

    id: str

    call_id: str

    status: Literal["in_progress", "completed", "incomplete"]

    type: Literal["video_read_call"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""

    compression: Optional[float] = None

    end_seconds: Optional[float] = None

    execution: Optional[Literal["client", "server"]] = None

    file_id: Optional[str] = None
    """The uploaded video file ID for a server read."""

    frames: Optional[BetaResponseVideoFrameOptions] = None
    """Frame sampling, resizing, and crop options for a video read."""

    modalities: Optional[List[Literal["frames", "audio"]]] = None

    start_seconds: Optional[float] = None

    video_id: Optional[str] = None
