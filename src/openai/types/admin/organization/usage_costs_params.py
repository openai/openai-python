# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import List, Union
from typing_extensions import Literal, Required, TypedDict

from ...._types import SequenceNotStr
from .cost_model_family_param import CostModelFamilyParam

__all__ = ["UsageCostsParams"]


class UsageCostsParams(TypedDict, total=False):
    start_time: Required[int]
    """Start time (Unix seconds) of the query time range, inclusive."""

    api_key_ids: SequenceNotStr[str]
    """Return only costs for these API keys."""

    api_source: Literal["agents_api", "unlabeled"]
    """
    Filter by product attribution. agents_api selects activity attributed to Agents;
    unlabeled selects all other activity this endpoint reports, including missing or
    unknown attribution. Unlabeled does not necessarily mean Direct API usage. Omit
    to include all eligible sources.
    """

    bucket_width: Literal["1d"]
    """Width of each time bucket in response.

    Currently only `1d` is supported, default to `1d`.
    """

    end_time: int
    """End time (Unix seconds) of the query time range, exclusive."""

    group_by: List[
        Literal["project_id", "user_id", "line_item", "api_key_id", "model_family", "api_source", "completion_window"]
    ]
    """Group the costs by the specified fields.

    Supported fields include `project_id`, `user_id`, `line_item`, `api_key_id`,
    `model_family`, `api_source`, and `completion_window`. Support for combining
    `user_id` with `project_id` grouping or the `project_ids` filter depends on the
    organization and requested time range. Unsupported combinations return HTTP 400.
    When grouped by `api_source`, results use `agents_api` for attributed Agents API
    activity and `unlabeled` for all other activity. Without source grouping,
    `api_source` is null. When grouped by `model_family`, results include the
    billing reporting-family label. Charges without a mapping remain in the null
    family group so totals still reconcile. Without family grouping, `model_family`
    is null, including when a family filter is used. Family names may be added over
    time; clients should accept names they do not recognize. When grouped by
    `completion_window`, results use `2h`, `8h`, or `unlabeled` when no known or
    applicable window is available. Without window grouping, `completion_window` is
    null. Unlabeled does not imply Standard traffic. The field may be omitted when
    completion-window reporting is unavailable. Batch's 24h window and legacy Flex
    scheduling are not included. Existing line item names and exact-name filters are
    unchanged. Keep the same grouping and filters when following `next_page`.
    """

    limit: int
    """A limit on the number of buckets to be returned.

    Limit can range between 1 and 180, and the default is 7.
    """

    line_items: SequenceNotStr[str]
    """Return only costs for these exact line item names.

    Each value must match the complete `line_item` value, for example
    `gpt-6.3-astra, input_tokens`.
    """

    model_families: Union[
        str,
        Literal["gpt-5.5", "gpt-5.4", "gpt-5.2", "gpt-5.1", "gpt-5", "gpt-4.1", "gpt-4o", "o3", "o4-mini"],
        SequenceNotStr[CostModelFamilyParam],
    ]
    """Filter by exact billing reporting-family names.

    Pass one name or repeat model_families[] for multiple names; any listed name may
    match, and other filters still apply. Unknown nonempty names match no records.
    Omit for all families. Empty strings, empty arrays, and empty array entries are
    invalid. Wildcards, aliases, and a selector for the null family are not
    supported.
    """

    page: str
    """A cursor for use in pagination.

    Corresponding to the `next_page` field from the previous response.
    """

    project_ids: SequenceNotStr[str]
    """Return only costs for these projects."""
