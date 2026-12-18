# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Iterable
from typing_extensions import Required, TypedDict

from .beta_tool_update_entry_param import BetaToolUpdateEntryParam

__all__ = ["BetaReplaceToolUpdateParam"]


class BetaReplaceToolUpdateParam(TypedDict, total=False):
    replace: Required[Iterable[BetaToolUpdateEntryParam]]
    """Replace the active tools with these entries. An empty array clears all tools."""
