# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from ....._utils import PropertyInfo
from ....._models import BaseModel

__all__ = [
    "HealthAlert",
    "Dimensions",
    "Measurement",
    "MeasurementErrorRate",
    "MeasurementPromptCacheHitRate",
    "MeasurementRateLimitUtilization",
    "MeasurementServiceTierFallbackRate",
    "Window",
]


class Dimensions(BaseModel):
    model: Optional[str] = None

    project_id: Optional[str] = None

    service_tier: Optional[str] = None

    http_status: Optional[int] = None
    """Independently evaluated 4xx or 5xx code.

    Omitted for legacy aggregate snapshots and other alert types.
    """

    observability_tag: Optional[str] = None


class MeasurementErrorRate(BaseModel):
    error_count: int
    """
    Requests with dimensions.http_status for per-status rules; all 5xx errors for
    legacy aggregate snapshots.
    """

    request_count: int
    """All matching requests, including successes and other HTTP statuses."""

    threshold: float

    type: Literal["error_rate"]

    value: float


class MeasurementPromptCacheHitRate(BaseModel):
    cached_input_token_count: int

    input_token_count: int

    threshold: float

    type: Literal["prompt_cache_hit_rate"]

    value: float


class MeasurementRateLimitUtilization(BaseModel):
    consecutive_minutes: int
    """Configured consecutive breaching minutes required to trigger."""

    metric: Literal["rpm", "tpm"]

    rate_limit_scope: str
    """Enforced quota scope, which can be shared by multiple models."""

    threshold: float

    type: Literal["rate_limit_utilization"]

    value: float
    """Peak utilization of the enforced bucket in the evaluated minute."""


class MeasurementServiceTierFallbackRate(BaseModel):
    eligible_attempt_count: int
    """Eligible routing attempts in the evaluated window."""

    fallback_count: int
    """Eligible attempts downgraded to standard due to capacity."""

    source_tier: Literal["fast"]
    """Effective requested service tier."""

    threshold: float

    type: Literal["service_tier_fallback_rate"]

    value: float
    """Fallback count divided by eligible attempt count."""


Measurement: TypeAlias = Annotated[
    Union[
        MeasurementErrorRate,
        MeasurementPromptCacheHitRate,
        MeasurementRateLimitUtilization,
        MeasurementServiceTierFallbackRate,
    ],
    PropertyInfo(discriminator="type"),
]


class Window(BaseModel):
    ended_at: int
    """Exclusive window end, in Unix seconds."""

    started_at: int
    """Inclusive window start, in Unix seconds."""


class HealthAlert(BaseModel):
    id: str

    alert_rule_id: str

    created_at: int
    """Initial notification persistence, in Unix seconds."""

    dimensions: Dimensions

    measurement: Measurement

    object: Literal["health.alert", "service_health.alert"]

    occurred_at: int
    """Evaluated transition time, in Unix seconds."""

    type: Literal["triggered", "resolved"]

    window: Window

    group_by: Optional[List[str]] = None
    """Present only on legacy notifications."""
