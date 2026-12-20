# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Iterable
from typing_extensions import TypedDict

from .beta_tool_reference_param import BetaToolReferenceParam
from .beta_tool_update_entry_param import BetaToolUpdateEntryParam

__all__ = ["BetaIncrementalToolUpdateParam"]


class BetaIncrementalToolUpdateParam(TypedDict, total=False):
    add: Iterable[BetaToolUpdateEntryParam]
    """Add or update tool definitions, or restore tools by reference."""

    remove: Iterable[BetaToolReferenceParam]
    """Disable the tools selected by these references."""
