# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseClockCallParamParam"]


class BetaResponseClockCallParamParam(TypedDict, total=False):
    id: Required[str]

    call_id: Required[str]

    type: Required[Literal["clock_call"]]
