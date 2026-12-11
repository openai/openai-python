# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from .beta_response_video_metadata_input_param import BetaResponseVideoMetadataInputParam

__all__ = ["BetaResponseVideoMetadataCallOutputInputParam", "Output", "Agent"]

Output: TypeAlias = Union[BetaResponseVideoMetadataInputParam, str]


class Agent(TypedDict, total=False):
    """The agent that produced this item."""

    agent_name: Required[str]
    """The canonical name of the agent that produced this item."""


class BetaResponseVideoMetadataCallOutputInputParam(TypedDict, total=False):
    """Source video metadata or a diagnostic from a server metadata call."""

    call_id: Required[str]

    output: Required[Output]
    """Properties of the source video."""

    type: Required[Literal["video_metadata_call_output"]]

    id: Optional[str]

    agent: Optional[Agent]
    """The agent that produced this item."""

    execution: Literal["client", "server"]
