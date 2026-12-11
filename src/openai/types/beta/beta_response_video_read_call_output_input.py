# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union, Optional
from typing_extensions import Literal, TypeAlias

from ..._models import BaseModel
from .beta_response_video_media_input import BetaResponseVideoMediaInput

__all__ = ["BetaResponseVideoReadCallOutputInput", "Output", "Agent"]

Output: TypeAlias = Union[BetaResponseVideoMediaInput, str]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseVideoReadCallOutputInput(BaseModel):
    """Media or a diagnostic supplied in response to a video read call."""

    call_id: str

    execution: Literal["client", "server"]

    output: Output
    """Return a diagnostic string if the requested media could not be read."""

    status: Literal["completed"]
    """The tool finished processing the call and returned media or a diagnostic."""

    type: Literal["video_read_call_output"]

    id: Optional[str] = None

    agent: Optional[Agent] = None
    """The agent that produced this item."""
