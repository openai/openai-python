# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["ResponseCurrentTimeReminder"]


class ResponseCurrentTimeReminder(BaseModel):
    """A reminder of the current UTC time that the server supplied to the model."""

    id: str

    current_time: str
    """RFC 3339 timestamp in UTC."""

    type: Literal["current_time_reminder"]
