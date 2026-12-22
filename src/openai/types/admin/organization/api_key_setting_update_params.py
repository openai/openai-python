# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

from .api_key_creation_update_param import APIKeyCreationUpdateParam

__all__ = ["APIKeySettingUpdateParams"]


class APIKeySettingUpdateParams(TypedDict, total=False):
    creation: Required[APIKeyCreationUpdateParam]
