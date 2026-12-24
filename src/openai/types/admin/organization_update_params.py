# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import Required, TypeAlias, TypedDict

__all__ = [
    "OrganizationUpdateParams",
    "UpdateOrganizationProfileBodyTitleUpdate",
    "UpdateOrganizationProfileBodyDescriptionUpdate",
]


class UpdateOrganizationProfileBodyTitleUpdate(TypedDict, total=False):
    title: Required[str]

    description: str


class UpdateOrganizationProfileBodyDescriptionUpdate(TypedDict, total=False):
    description: Required[str]

    title: str


OrganizationUpdateParams: TypeAlias = Union[
    UpdateOrganizationProfileBodyTitleUpdate, UpdateOrganizationProfileBodyDescriptionUpdate
]
