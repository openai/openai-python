# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["ResponseClockCall"]


class ResponseClockCall(BaseModel):
    """A call to the hosted clock. The server provides the result automatically."""

    id: str

    call_id: str

    type: Literal["clock_call"]
