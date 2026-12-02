# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

__all__ = ["AlertRuleDeleteParams"]


class AlertRuleDeleteParams(TypedDict, total=False):
    project_id: Required[str]

    expected_version: Required[int]
