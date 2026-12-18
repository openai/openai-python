# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List

from ..._models import BaseModel
from .beta_tool_update_entry import BetaToolUpdateEntry

__all__ = ["BetaReplaceToolUpdate"]


class BetaReplaceToolUpdate(BaseModel):
    replace: List[BetaToolUpdateEntry]
    """Replace the active tools with these entries. An empty array clears all tools."""
