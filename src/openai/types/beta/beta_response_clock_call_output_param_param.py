# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseClockCallOutputParamParam"]


class BetaResponseClockCallOutputParamParam(TypedDict, total=False):
    id: Required[str]

    call_id: Required[str]

    output: Required[str]
    """RFC 3339 timestamp in UTC."""

    type: Required[Literal["clock_call_output"]]
