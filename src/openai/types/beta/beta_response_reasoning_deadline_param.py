# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseReasoningDeadlineParam"]


class BetaResponseReasoningDeadlineParam(BaseModel):
    id: str

    deadline: str
    """RFC 3339 timestamp in UTC."""

    reason: Literal["activated", "turn_start", "updated"]

    type: Literal["reasoning_deadline"]
