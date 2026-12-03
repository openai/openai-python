# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ......_models import BaseModel
from ...project_api_key_spend_limit import ProjectAPIKeySpendLimit

__all__ = ["APIKeyCreateResponse"]


class APIKeyCreateResponse(BaseModel):
    id: str
    """The identifier of the API key."""

    created_at: int
    """The Unix timestamp (in seconds) when the API key was created."""

    name: str
    """The name of the API key."""

    object: Literal["organization.project.service_account.api_key"]
    """The object type, which is always `organization.project.service_account.api_key`"""

    value: str
    """The unredacted API key value."""

    expires_at: Optional[int] = None
    """
    The Unix timestamp (in seconds) when the API key expires, or null if it does not
    expire.
    """

    spend_limit: Optional[ProjectAPIKeySpendLimit] = None
    """The hard spend limit for this API key, or null if no limit is configured."""
