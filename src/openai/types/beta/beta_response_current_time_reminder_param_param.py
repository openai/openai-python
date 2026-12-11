# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseCurrentTimeReminderParamParam"]


class BetaResponseCurrentTimeReminderParamParam(TypedDict, total=False):
    id: Required[str]

    current_time: Required[str]
    """RFC 3339 timestamp in UTC."""

    type: Required[Literal["current_time_reminder"]]
