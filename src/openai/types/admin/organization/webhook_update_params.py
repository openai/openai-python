# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import TypedDict

from ...._types import SequenceNotStr

__all__ = ["WebhookUpdateParams"]


class WebhookUpdateParams(TypedDict, total=False):
    event_types: SequenceNotStr[str]
    """The complete set of event types that should trigger deliveries."""

    name: str
    """A new human-readable name for the webhook endpoint."""

    url: str
    """A new HTTPS URL that receives webhook deliveries."""
