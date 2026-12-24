# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Iterable
from typing_extensions import Literal, Required, TypedDict

from .projects.project_optional_service_tier import ProjectOptionalServiceTier

__all__ = ["ServiceTierSettingUpdateParams"]


class ServiceTierSettingUpdateParams(TypedDict, total=False):
    enabled_tiers: Required[Union[Literal["all"], Iterable[ProjectOptionalServiceTier]]]
    """Additional service tiers that requests in this organization can use.

    Use `"all"` to allow current and future tiers, or `[]` to allow only Standard.
    Project settings and tier eligibility still apply.
    """
