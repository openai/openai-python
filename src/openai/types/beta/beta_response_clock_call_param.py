# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseClockCallParam"]


class BetaResponseClockCallParam(BaseModel):
    id: str

    call_id: str

    type: Literal["clock_call"]
