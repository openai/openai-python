# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional

from ..._models import BaseModel
from .beta_tool_reference import BetaToolReference
from .beta_tool_update_entry import BetaToolUpdateEntry

__all__ = ["BetaIncrementalToolUpdate"]


class BetaIncrementalToolUpdate(BaseModel):
    add: Optional[List[BetaToolUpdateEntry]] = None
    """Add or update tool definitions, or restore tools by reference."""

    remove: Optional[List[BetaToolReference]] = None
    """Disable the tools selected by these references."""
