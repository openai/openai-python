# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ....._models import BaseModel
from ..project_api_key_spend_limit import ProjectAPIKeySpendLimit

__all__ = ["ServiceAccountCreateResponse", "APIKey"]


class APIKey(BaseModel):
    id: str

    created_at: int

    name: str

    object: Literal["organization.project.service_account.api_key"]
    """The object type, which is always `organization.project.service_account.api_key`"""

    value: str

    expires_at: Optional[int] = None
    """
    The Unix timestamp (in seconds) when the API key expires, or null if it does not
    expire.
    """

    spend_limit: Optional[ProjectAPIKeySpendLimit] = None
    """Represents a hard spend limit configured for a project API key."""


class ServiceAccountCreateResponse(BaseModel):
    id: str

    api_key: Optional[APIKey] = None

    created_at: int

    name: str

    object: Literal["organization.project.service_account"]

    role: Literal["member", "none"]
    """Service accounts created with default project membership have role `member`.

    Accounts created with `create_service_account_only` have role `none`.
    """
