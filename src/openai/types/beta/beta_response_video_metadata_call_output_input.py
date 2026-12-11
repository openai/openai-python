# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union, Optional
from typing_extensions import Literal, TypeAlias

from ..._models import BaseModel
from .beta_response_video_metadata_input import BetaResponseVideoMetadataInput

__all__ = ["BetaResponseVideoMetadataCallOutputInput", "Output", "Agent"]

Output: TypeAlias = Union[BetaResponseVideoMetadataInput, str]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseVideoMetadataCallOutputInput(BaseModel):
    """Source video metadata or a diagnostic from a server metadata call."""

    call_id: str

    output: Output
    """Properties of the source video."""

    type: Literal["video_metadata_call_output"]

    id: Optional[str] = None

    agent: Optional[Agent] = None
    """The agent that produced this item."""

    execution: Optional[Literal["client", "server"]] = None
