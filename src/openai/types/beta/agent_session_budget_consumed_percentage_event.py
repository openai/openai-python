# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["AgentSessionBudgetConsumedPercentageEvent", "SpendControl"]


class SpendControl(BaseModel):
    """The limit used for this crossing, unaffected by later budget edits."""

    currency: Literal["usd"]
    """The currency of the limit, always USD."""

    limit: int
    """The positive limit in USD cents at the time of this event."""


class AgentSessionBudgetConsumedPercentageEvent(BaseModel):
    """
    Emitted when recorded spend crosses an OpenAI-defined percentage of the session limit. A jump across several thresholds emits only the highest newly crossed threshold.
    """

    event_id: str
    """The unique event ID. Retries of this crossing retain the same ID."""

    session_id: str
    """The session whose spending crossed the threshold."""

    spend_control: SpendControl
    """The limit used for this crossing, unaffected by later budget edits."""

    threshold_percentage: int
    """The highest newly crossed integer percentage. Additional values may be enabled."""

    type: Literal["agent.session.budget_consumed_percentage"]
    """The type of the object. Always `agent.session.budget_consumed_percentage`."""

    obfuscation: Optional[str] = None
    """Random alphanumeric padding. Present when stream obfuscation is enabled."""
