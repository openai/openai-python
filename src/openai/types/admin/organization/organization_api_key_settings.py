# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ...._models import BaseModel

__all__ = ["OrganizationAPIKeySettings", "Creation", "CreationServiceAccountKeys", "CreationUserOwnedProjectKeys"]


class CreationServiceAccountKeys(BaseModel):
    allowed: bool
    """Whether new keys of this type can be created."""


class CreationUserOwnedProjectKeys(BaseModel):
    allowed: bool
    """Whether new keys of this type can be created."""


class Creation(BaseModel):
    """Null when governance is unavailable."""

    service_account_keys: CreationServiceAccountKeys

    user_owned_project_keys: CreationUserOwnedProjectKeys


class OrganizationAPIKeySettings(BaseModel):
    creation: Optional[Creation] = None
    """Null when governance is unavailable."""

    object: Literal["organization.api_key_settings"]
