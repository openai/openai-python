# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

from .tool_definition_param import ToolDefinitionParam

__all__ = ["ToolDefinitionEntryParam"]


class ToolDefinitionEntryParam(TypedDict, total=False):
    definition: Required[ToolDefinitionParam]
    """A tool that can be used to generate a response."""
