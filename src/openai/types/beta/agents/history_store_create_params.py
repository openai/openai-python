# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Dict
from typing_extensions import TypedDict

__all__ = ["HistoryStoreCreateParams"]


class HistoryStoreCreateParams(TypedDict, total=False):
    metadata: Dict[str, str]

    name: str
