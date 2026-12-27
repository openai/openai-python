# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ....._models import BaseModel

__all__ = ["ProjectAPIKeyExpiryPolicy", "EffectiveMaxExpirySeconds"]


class EffectiveMaxExpirySeconds(BaseModel):
    """The shortest configured limit and its source. Null when expiration is optional."""

    source: Literal["organization", "project"]
    """The scope that sets the effective limit.

    If the limits are equal, the source is `project`.
    """

    value: int
    """
    A key must expire within this many seconds of creation or its latest expiration
    update. Changing the limit leaves existing expiration dates unchanged.
    """


class ProjectAPIKeyExpiryPolicy(BaseModel):
    effective_max_expiry_seconds: Optional[EffectiveMaxExpirySeconds] = None
    """The shortest configured limit and its source. Null when expiration is optional."""

    max_expiry_seconds: Optional[int] = None
    """
    The project's saved limit in seconds, even if the organization sets a shorter
    limit. This value is null if the project has no limit or expiry policies are
    disabled.
    """

    object: Literal["project.api_key_expiry_policy"]
