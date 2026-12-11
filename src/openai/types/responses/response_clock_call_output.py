# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["ResponseClockCallOutput"]


class ResponseClockCallOutput(BaseModel):
    """The UTC time returned by the hosted clock for the matching `call_id`."""

    id: str

    call_id: str

    output: str
    """RFC 3339 timestamp in UTC."""

    type: Literal["clock_call_output"]
