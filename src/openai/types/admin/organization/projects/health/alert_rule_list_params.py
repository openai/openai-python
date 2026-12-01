# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, TypedDict

__all__ = ["AlertRuleListParams"]


class AlertRuleListParams(TypedDict, total=False):
    enabled: bool

    limit: int

    page: str

    type: Literal["error_rate", "prompt_cache_hit_rate", "rate_limit_utilization", "service_tier_fallback_rate"]
