# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union, Optional
from typing_extensions import Literal, TypeAlias

from ..._models import BaseModel
from .beta_response_video_metadata import BetaResponseVideoMetadata

__all__ = ["BetaResponseVideoMetadataCallOutput", "Output", "Agent"]

Output: TypeAlias = Union[BetaResponseVideoMetadata, str]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseVideoMetadataCallOutput(BaseModel):
    """Metadata returned in response to a video call."""

    id: str

    call_id: str

    execution: Literal["client", "server"]

    output: Output
    """Properties of the source video."""

    type: Literal["video_metadata_call_output"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""
