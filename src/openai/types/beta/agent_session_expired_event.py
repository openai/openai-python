# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel
from .agent_session import AgentSession

__all__ = ["AgentSessionExpiredEvent"]


class AgentSessionExpiredEvent(BaseModel):
    """Emitted before the stream closes when the session expires."""

    event_id: str
    """The unique ID of the event."""

    session: AgentSession
    """The final session snapshot."""

    type: Literal["agent.session.expired"]
    """The type of the object. Always `agent.session.expired`."""

    obfuscation: Optional[str] = None
    """Random alphanumeric padding. Present when stream obfuscation is enabled."""
