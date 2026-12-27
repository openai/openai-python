# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ...._models import BaseModel

__all__ = ["OrganizationAPIKeyExpiryPolicy"]


class OrganizationAPIKeyExpiryPolicy(BaseModel):
    max_expiry_seconds: Optional[int] = None
    """
    When you create a key or update its expiration, the key must expire within this
    many seconds. If null, this policy does not require expiration. Changing the
    limit does not change existing expiration dates.
    """

    object: Literal["organization.api_key_expiry_policy"]
