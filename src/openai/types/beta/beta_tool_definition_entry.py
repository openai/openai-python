# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from ..._models import BaseModel
from .beta_tool_definition import BetaToolDefinition

__all__ = ["BetaToolDefinitionEntry"]


class BetaToolDefinitionEntry(BaseModel):
    definition: BetaToolDefinition
    """A tool that can be used to generate a response."""
