# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional
from typing_extensions import Literal

from pydantic import Field as FieldInfo

from ...._models import BaseModel

__all__ = ["OrganizationWebhookEndpoint"]


class OrganizationWebhookEndpoint(BaseModel):
    id: str
    """The unique ID of the webhook endpoint."""

    created_at: int
    """The Unix timestamp when the endpoint was created."""

    event_types: List[str]
    """The event types that trigger deliveries to this endpoint."""

    name: str
    """The human-readable name of the endpoint."""

    object: Literal["webhook_endpoint"]
    """The object type, which is always webhook_endpoint."""

    signing_secret_hint: Optional[str] = None
    """A masked hint for the endpoint's signing secret."""

    updated_at: Optional[int] = None
    """Last configuration or signing-secret change.

    Null for legacy endpoints without a timestamp.
    """

    url: str = FieldInfo(repr=False)
    """The HTTPS URL that receives webhook deliveries."""
