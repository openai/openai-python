# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseReasoningDeadline", "Agent"]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseReasoningDeadline(BaseModel):
    """The UTC deadline for the current turn of persistent reasoning."""

    id: str

    deadline: str
    """RFC 3339 timestamp in UTC."""

    reason: Literal["activated", "turn_start", "updated"]
    """
    `activated` starts persistent reasoning, `turn_start` renews it for a new user
    turn after a final answer, and `updated` records an explicit renewal.
    """

    type: Literal["reasoning_deadline"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""
