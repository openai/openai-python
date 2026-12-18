# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .beta_tool_reference_entry import BetaToolReferenceEntry
from .beta_tool_definition_entry import BetaToolDefinitionEntry

__all__ = ["BetaToolUpdateEntry"]

BetaToolUpdateEntry: TypeAlias = Union[BetaToolDefinitionEntry, BetaToolReferenceEntry]
