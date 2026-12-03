# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import Literal, Required, TypedDict

from ....._types import SequenceNotStr

__all__ = ["APIKeyUpdateParams", "SpendLimit"]


class APIKeyUpdateParams(TypedDict, total=False):
    project_id: Required[str]

    expires_in_seconds: int
    """Number of seconds from this request until the API key expires.

    Must comply with the organization and project expiry policies. Expired keys
    cannot be updated. Retrying resets the expiry relative to the new request. Omit
    to keep the current expiration.
    """

    scopes: SequenceNotStr[str]
    """Replace the API key scope restrictions.

    Omit to leave scopes unchanged. An empty array removes key restrictions (All
    permissions), subject to the owner's effective permissions. Use ["api.all.read"]
    for read-only access. Scopes do not change the owner's roles or grant
    administrative permissions.
    """

    spend_limit: Optional[SpendLimit]
    """The monthly hard spend limit for this API key.

    Set to `null` to remove the limit.
    """


class SpendLimit(TypedDict, total=False):
    """The monthly hard spend limit for this API key.

    Set to `null` to remove the limit.
    """

    currency: Required[Literal["USD"]]
    """The currency for the threshold amount. Currently, only `USD` is supported."""

    interval: Required[Literal["month"]]
    """The time interval for evaluating spend against the threshold.

    Currently, only `month` is supported.
    """

    threshold_amount: Required[int]
    """The monthly hard spend limit amount, in USD cents."""
