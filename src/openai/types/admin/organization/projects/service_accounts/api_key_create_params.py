# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import Literal, Required, TypedDict

from ......_types import SequenceNotStr

__all__ = ["APIKeyCreateParams", "SpendLimit"]


class APIKeyCreateParams(TypedDict, total=False):
    project_id: Required[str]
    """The ID of the project."""

    expires_in_seconds: Optional[int]
    """Number of seconds until the API key expires."""

    name: str
    """API key name."""

    scopes: SequenceNotStr[str]
    """API key scopes."""

    spend_limit: Optional[SpendLimit]
    """The monthly hard spend limit for the new API key."""


class SpendLimit(TypedDict, total=False):
    """The monthly hard spend limit for the new API key."""

    currency: Required[Literal["USD"]]
    """The currency for the threshold amount. Currently, only `USD` is supported."""

    interval: Required[Literal["month"]]
    """The time interval for evaluating spend against the threshold.

    Currently, only `month` is supported.
    """

    threshold_amount: Required[int]
    """The monthly hard spend limit amount, in USD cents."""
