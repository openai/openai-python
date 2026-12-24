# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import Required, TypeAlias, TypedDict

__all__ = [
    "APIKeyCreationUpdateParam",
    "UserOwnedProjectKeysUpdate",
    "UserOwnedProjectKeysUpdateUserOwnedProjectKeys",
    "UserOwnedProjectKeysUpdateServiceAccountKeys",
    "ServiceAccountKeysUpdate",
    "ServiceAccountKeysUpdateServiceAccountKeys",
    "ServiceAccountKeysUpdateUserOwnedProjectKeys",
]


class UserOwnedProjectKeysUpdateUserOwnedProjectKeys(TypedDict, total=False):
    allowed: Required[bool]
    """Whether new keys of this type can be created."""


class UserOwnedProjectKeysUpdateServiceAccountKeys(TypedDict, total=False):
    allowed: Required[bool]
    """Whether new keys of this type can be created."""


class UserOwnedProjectKeysUpdate(TypedDict, total=False):
    user_owned_project_keys: Required[UserOwnedProjectKeysUpdateUserOwnedProjectKeys]

    service_account_keys: UserOwnedProjectKeysUpdateServiceAccountKeys


class ServiceAccountKeysUpdateServiceAccountKeys(TypedDict, total=False):
    allowed: Required[bool]
    """Whether new keys of this type can be created."""


class ServiceAccountKeysUpdateUserOwnedProjectKeys(TypedDict, total=False):
    allowed: Required[bool]
    """Whether new keys of this type can be created."""


class ServiceAccountKeysUpdate(TypedDict, total=False):
    service_account_keys: Required[ServiceAccountKeysUpdateServiceAccountKeys]

    user_owned_project_keys: ServiceAccountKeysUpdateUserOwnedProjectKeys


APIKeyCreationUpdateParam: TypeAlias = Union[UserOwnedProjectKeysUpdate, ServiceAccountKeysUpdate]
