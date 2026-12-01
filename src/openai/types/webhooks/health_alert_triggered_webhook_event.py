# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["HealthAlertTriggeredWebhookEvent", "Data"]


class Data(BaseModel):
    """Event data payload."""

    id: str
    """The ID of the immutable health alert notification."""


class HealthAlertTriggeredWebhookEvent(BaseModel):
    """Sent when a health alert is triggered.

    Retrieve the notification using `data.id` and an organization Admin API key.
    """

    id: str
    """The unique ID of the event."""

    created_at: int
    """The Unix timestamp (in seconds) of when the event was created."""

    data: Data
    """Event data payload."""

    object: Literal["event"]
    """The object of the event. Always `event`."""

    type: Literal["health.alert.triggered"]
    """The type of the event. Always `health.alert.triggered`."""
