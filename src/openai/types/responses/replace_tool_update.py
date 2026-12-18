# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List

from ..._models import BaseModel
from .tool_update_entry import ToolUpdateEntry

__all__ = ["ReplaceToolUpdate"]


class ReplaceToolUpdate(BaseModel):
    replace: List[ToolUpdateEntry]
    """Replace the active tools with these entries. An empty array clears all tools."""
