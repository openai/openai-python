# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .beta_tool_reference_entry_param import BetaToolReferenceEntryParam
from .beta_tool_definition_entry_param import BetaToolDefinitionEntryParam

__all__ = ["BetaToolUpdateEntryParam"]

BetaToolUpdateEntryParam: TypeAlias = Union[BetaToolDefinitionEntryParam, BetaToolReferenceEntryParam]
