# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List
from typing_extensions import Literal

from ...._models import BaseModel

__all__ = ["OrganizationWebhookEventTypeList"]


class OrganizationWebhookEventTypeList(BaseModel):
    """Webhook event types available to the authenticated organization."""

    data: List[str]
    """The webhook event types available to the authenticated organization."""

    object: Literal["list"]
    """The object type, which is always list."""
