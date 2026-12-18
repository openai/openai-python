# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .tool_reference_entry import ToolReferenceEntry
from .tool_definition_entry import ToolDefinitionEntry

__all__ = ["ToolUpdateEntry"]

ToolUpdateEntry: TypeAlias = Union[ToolDefinitionEntry, ToolReferenceEntry]
