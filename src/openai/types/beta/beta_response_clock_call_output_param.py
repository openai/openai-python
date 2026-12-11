# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseClockCallOutputParam"]


class BetaResponseClockCallOutputParam(BaseModel):
    id: str

    call_id: str

    output: str
    """RFC 3339 timestamp in UTC."""

    type: Literal["clock_call_output"]
