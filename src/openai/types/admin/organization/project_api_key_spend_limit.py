# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ...._models import BaseModel

__all__ = ["ProjectAPIKeySpendLimit", "Enforcement"]


class Enforcement(BaseModel):
    """The current enforcement state of the hard spend limit."""

    status: Literal["inactive", "enforcing"]
    """
    The status is `enforcing` while the spend limit is blocking requests made with
    this API key, and `inactive` otherwise.
    """


class ProjectAPIKeySpendLimit(BaseModel):
    """Represents a hard spend limit configured for a project API key."""

    currency: Literal["USD"]
    """The currency for the threshold amount. Currently, only `USD` is supported."""

    enforcement: Enforcement
    """The current enforcement state of the hard spend limit."""

    interval: Literal["month"]
    """The time interval for evaluating spend against the threshold.

    Currently, only `month` is supported.
    """

    threshold_amount: int
    """The monthly hard spend limit amount, in USD cents."""
