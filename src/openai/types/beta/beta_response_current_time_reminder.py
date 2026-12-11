# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseCurrentTimeReminder", "Agent"]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseCurrentTimeReminder(BaseModel):
    """A reminder of the current UTC time that the server supplied to the model."""

    id: str

    current_time: str
    """RFC 3339 timestamp in UTC."""

    type: Literal["current_time_reminder"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""
