# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from ....._utils import PropertyInfo
from ....._models import BaseModel

__all__ = [
    "HealthAlertRule",
    "Condition",
    "ConditionErrorRate",
    "ConditionPromptCacheHitRate",
    "ConditionRateLimitUtilization",
    "ConditionServiceTierFallbackRate",
    "Filters",
    "Notifications",
    "NotificationsEmail",
    "NotificationsWebhook",
]


class ConditionErrorRate(BaseModel):
    status_class: Literal["all", "4xx", "5xx"]

    status_codes: Optional[List[int]] = None

    threshold: float

    type: Literal["error_rate"]

    window_seconds: int


class ConditionPromptCacheHitRate(BaseModel):
    threshold: float

    type: Literal["prompt_cache_hit_rate"]


class ConditionRateLimitUtilization(BaseModel):
    consecutive_minutes: int

    metric: Literal["rpm", "tpm"]

    threshold: float

    type: Literal["rate_limit_utilization"]


class ConditionServiceTierFallbackRate(BaseModel):
    source_tier: Literal["fast"]

    threshold: float

    type: Literal["service_tier_fallback_rate"]


Condition: TypeAlias = Annotated[
    Union[
        ConditionErrorRate, ConditionPromptCacheHitRate, ConditionRateLimitUtilization, ConditionServiceTierFallbackRate
    ],
    PropertyInfo(discriminator="type"),
]


class Filters(BaseModel):
    models: List[str]

    observability_tags: List[str]

    project_ids: List[str]

    service_tiers: List[Literal["default", "priority", "flex", "scale"]]


class NotificationsEmail(BaseModel):
    addresses: List[str]

    enabled: bool

    org_owners: bool

    project_owners: bool


class NotificationsWebhook(BaseModel):
    enabled: bool


class Notifications(BaseModel):
    email: NotificationsEmail

    webhook: NotificationsWebhook


class HealthAlertRule(BaseModel):
    id: str

    condition: Condition

    created_at: int

    enabled: bool

    filters: Filters

    name: str

    notifications: Notifications

    object: Literal["health.alert_rule"]

    organization_id: str

    updated_at: int

    version: int
