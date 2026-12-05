# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import TypedDict

__all__ = ["HistoryStoreListParams"]


class HistoryStoreListParams(TypedDict, total=False):
    limit: Optional[int]

    page: Optional[str]
    """Pass the next cursor from the previous page, even if that page was empty."""
