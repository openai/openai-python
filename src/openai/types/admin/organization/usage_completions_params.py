# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import List
from typing_extensions import Literal, Required, TypedDict

from ...._types import SequenceNotStr

__all__ = ["UsageCompletionsParams"]


class UsageCompletionsParams(TypedDict, total=False):
    start_time: Required[int]
    """Start time (Unix seconds) of the query time range, inclusive."""

    api_key_ids: SequenceNotStr[str]
    """Return only usage for these API keys."""

    api_source: Literal["agents_api", "unlabeled"]
    """
    Filter by product attribution. agents_api selects activity attributed to Agents;
    unlabeled selects all other activity this endpoint reports, including missing or
    unknown attribution. Unlabeled does not necessarily mean Direct API usage. Omit
    to include all eligible sources.
    """

    batch: bool
    """If `true`, return batch jobs only.

    If `false`, return non-batch jobs only. By default, return both.
    """

    bucket_width: Literal["1m", "1h", "1d"]
    """Width of each time bucket in response.

    Currently `1m`, `1h` and `1d` are supported, default to `1d`.
    """

    end_time: int
    """End time (Unix seconds) of the query time range, exclusive."""

    group_by: List[
        Literal[
            "project_id", "user_id", "api_key_id", "model", "batch", "service_tier", "api_source", "completion_window"
        ]
    ]
    """Group the usage data by the specified fields.

    Supported fields include `project_id`, `user_id`, `api_key_id`, `model`,
    `batch`, `service_tier`, `api_source`, `completion_window` or any combination of
    them. When grouped by `api_source`, results use `agents_api` for attributed
    Agents API activity and `unlabeled` for all other activity. Without source
    grouping, `api_source` is null. When grouped by `completion_window`, results use
    `2h`, `8h`, or `unlabeled` when no known or applicable window is available.
    Without window grouping, `completion_window` is null. Unlabeled does not imply
    Standard traffic. The field may be omitted when completion-window reporting is
    unavailable. Completion window is separate from `service_tier`; Batch's 24h
    window and legacy Flex scheduling are not included. Keep the same grouping and
    filters when following `next_page`.
    """

    limit: int
    """Specifies the number of buckets to return.

    - `bucket_width=1d`: default: 7, max: 31
    - `bucket_width=1h`: default: 24, max: 168
    - `bucket_width=1m`: default: 60, max: 1440
    """

    models: SequenceNotStr[str]
    """Return only usage for these models."""

    page: str
    """A cursor for use in pagination.

    Corresponding to the `next_page` field from the previous response.
    """

    project_ids: SequenceNotStr[str]
    """Return only usage for these projects."""

    user_ids: SequenceNotStr[str]
    """Return only usage for these users."""
