# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from ..._models import BaseModel
from .tool_definition import ToolDefinition

__all__ = ["ToolDefinitionEntry"]


class ToolDefinitionEntry(BaseModel):
    definition: ToolDefinition
    """A tool that can be used to generate a response."""
