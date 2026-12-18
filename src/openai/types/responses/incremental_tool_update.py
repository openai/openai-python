# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional

from ..._models import BaseModel
from .tool_reference import ToolReference
from .tool_update_entry import ToolUpdateEntry

__all__ = ["IncrementalToolUpdate"]


class IncrementalToolUpdate(BaseModel):
    add: Optional[List[ToolUpdateEntry]] = None
    """Add or update tool definitions, or restore tools by reference."""

    remove: Optional[List[ToolReference]] = None
    """Disable the tools selected by these references."""
