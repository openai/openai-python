# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseClockCall", "Agent"]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseClockCall(BaseModel):
    """A call to the hosted clock. The server provides the result automatically."""

    id: str

    call_id: str

    type: Literal["clock_call"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""
