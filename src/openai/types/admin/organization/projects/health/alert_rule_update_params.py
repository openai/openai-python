# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import List, Union, Iterable, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from ......_types import SequenceNotStr

__all__ = [
    "AlertRuleUpdateParams",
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


class AlertRuleUpdateParams(TypedDict, total=False):
    project_id: Required[str]

    expected_version: Required[int]

    condition: Condition
    """Update settings for the current condition type.

    To change the type, create a new alert rule.
    """

    enabled: bool

    filters: Filters

    name: str

    notifications: Notifications
    """Partially update notification settings.

    Omitted channels and fields retain their current values. An empty object resets
    both channels to disabled.
    """


class ConditionErrorRate(TypedDict, total=False):
    threshold: Required[float]

    type: Required[Literal["error_rate"]]

    window_seconds: Required[int]
    """Evaluation window in seconds. Must be 300, 900, or 1800 (5, 15, or 30 minutes)."""

    status_class: Literal["all", "4xx", "5xx"]

    status_codes: Optional[Iterable[int]]


class ConditionPromptCacheHitRate(TypedDict, total=False):
    threshold: Required[float]

    type: Required[Literal["prompt_cache_hit_rate"]]


class ConditionRateLimitUtilization(TypedDict, total=False):
    metric: Required[Literal["rpm", "tpm"]]

    type: Required[Literal["rate_limit_utilization"]]

    consecutive_minutes: Optional[int]

    threshold: Optional[float]


class ConditionServiceTierFallbackRate(TypedDict, total=False):
    threshold: Required[float]

    type: Required[Literal["service_tier_fallback_rate"]]

    source_tier: Optional[Literal["fast"]]


Condition: TypeAlias = Union[
    ConditionErrorRate, ConditionPromptCacheHitRate, ConditionRateLimitUtilization, ConditionServiceTierFallbackRate
]


class Filters(TypedDict, total=False):
    models: Optional[SequenceNotStr[str]]

    observability_tags: SequenceNotStr[str]

    project_ids: Optional[SequenceNotStr[str]]

    service_tiers: Optional[List[Literal["default", "priority", "flex", "scale"]]]


class NotificationsEmail(TypedDict, total=False):
    addresses: SequenceNotStr[str]

    enabled: bool

    org_owners: bool

    project_owners: bool


class NotificationsWebhook(TypedDict, total=False):
    enabled: bool


class Notifications(TypedDict, total=False):
    """Partially update notification settings.

    Omitted channels and fields retain their current values. An empty object resets both channels to disabled.
    """

    email: NotificationsEmail

    webhook: NotificationsWebhook
