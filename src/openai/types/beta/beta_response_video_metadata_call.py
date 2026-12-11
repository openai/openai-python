# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseVideoMetadataCall", "Agent"]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseVideoMetadataCall(BaseModel):
    """A request to return the source video's metadata."""

    id: str

    call_id: str

    execution: Literal["client", "server"]

    type: Literal["video_metadata_call"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""

    file_id: Optional[str] = None
    """The uploaded video file ID for a server read."""

    video_id: Optional[str] = None
