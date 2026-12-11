# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseReasoningDeadlineParamParam"]


class BetaResponseReasoningDeadlineParamParam(TypedDict, total=False):
    id: Required[str]

    deadline: Required[str]
    """RFC 3339 timestamp in UTC."""

    reason: Required[Literal["activated", "turn_start", "updated"]]

    type: Required[Literal["reasoning_deadline"]]
