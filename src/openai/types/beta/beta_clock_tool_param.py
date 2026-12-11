# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaClockToolParam"]


class BetaClockToolParam(TypedDict, total=False):
    type: Required[Literal["clock"]]
    """The tool type. Always `clock`."""
