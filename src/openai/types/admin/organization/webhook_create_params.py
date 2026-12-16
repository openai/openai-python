# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

from ...._types import SequenceNotStr

__all__ = ["WebhookCreateParams"]


class WebhookCreateParams(TypedDict, total=False):
    event_types: Required[SequenceNotStr[str]]
    """The event types that trigger deliveries to this endpoint."""

    name: Required[str]
    """A human-readable name for the webhook endpoint."""

    url: Required[str]
    """The HTTPS URL that receives webhook deliveries."""
