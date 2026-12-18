# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .tool_reference_entry_param import ToolReferenceEntryParam
from .tool_definition_entry_param import ToolDefinitionEntryParam

__all__ = ["ToolUpdateEntryParam"]

ToolUpdateEntryParam: TypeAlias = Union[ToolDefinitionEntryParam, ToolReferenceEntryParam]
