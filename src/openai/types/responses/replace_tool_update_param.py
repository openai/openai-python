# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Iterable
from typing_extensions import Required, TypedDict

from .tool_update_entry_param import ToolUpdateEntryParam

__all__ = ["ReplaceToolUpdateParam"]


class ReplaceToolUpdateParam(TypedDict, total=False):
    replace: Required[Iterable[ToolUpdateEntryParam]]
    """Replace the active tools with these entries. An empty array clears all tools."""
