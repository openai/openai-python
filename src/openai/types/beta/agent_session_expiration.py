# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["AgentSessionExpiration"]


class AgentSessionExpiration(BaseModel):
    anchor: Literal["last_active_at"]
    """Session timestamp from which to measure inactivity."""

    minutes: int
    """Minutes of inactivity before the session expires."""
