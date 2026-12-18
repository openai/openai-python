# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

from .beta_tool_definition_param import BetaToolDefinitionParam

__all__ = ["BetaToolDefinitionEntryParam"]


class BetaToolDefinitionEntryParam(TypedDict, total=False):
    definition: Required[BetaToolDefinitionParam]
    """A tool that can be used to generate a response."""
