# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Iterable
from typing_extensions import TypedDict

from .tool_reference_param import ToolReferenceParam
from .tool_update_entry_param import ToolUpdateEntryParam

__all__ = ["IncrementalToolUpdateParam"]


class IncrementalToolUpdateParam(TypedDict, total=False):
    add: Iterable[ToolUpdateEntryParam]
    """Add or update tool definitions, or restore tools by reference."""

    remove: Iterable[ToolReferenceParam]
    """Disable the tools selected by these references."""
