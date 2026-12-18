# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

from .tool_reference_param import ToolReferenceParam

__all__ = ["ToolReferenceEntryParam"]


class ToolReferenceEntryParam(TypedDict, total=False):
    reference: Required[ToolReferenceParam]
