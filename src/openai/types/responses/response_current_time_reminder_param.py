# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["ResponseCurrentTimeReminderParam"]


class ResponseCurrentTimeReminderParam(BaseModel):
    id: str

    current_time: str
    """RFC 3339 timestamp in UTC."""

    type: Literal["current_time_reminder"]
