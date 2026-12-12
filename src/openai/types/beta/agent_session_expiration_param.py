# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["AgentSessionExpirationParam"]


class AgentSessionExpirationParam(TypedDict, total=False):
    anchor: Required[Literal["last_active_at"]]
    """Session timestamp from which to measure inactivity."""

    minutes: Required[int]
    """Minutes of inactivity before the session expires."""
