# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union
from typing_extensions import Literal

from ...._models import BaseModel
from .projects.project_optional_service_tier import ProjectOptionalServiceTier

__all__ = ["OrganizationServiceTierSettings"]


class OrganizationServiceTierSettings(BaseModel):
    enabled_tiers: Union[Literal["all"], List[ProjectOptionalServiceTier]]
    """Additional service tiers that requests in this organization can use.

    Use `"all"` to allow current and future tiers, or `[]` to allow only Standard.
    Project settings and tier eligibility still apply.
    """

    object: Literal["organization.service_tier_settings"]
