# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ...._models import BaseModel

__all__ = ["OrganizationWebhookDeletion"]


class OrganizationWebhookDeletion(BaseModel):
    """Confirmation that the organization webhook endpoint was deleted."""

    id: str
    """The ID of the deleted webhook endpoint."""

    deleted: Literal[True]
    """Always true after deletion."""

    object: Literal["webhook_endpoint.deleted"]
    """The object type, which is always webhook_endpoint.deleted."""
