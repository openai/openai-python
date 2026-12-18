# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .mcp_tool_reference_param import McpToolReferenceParam
from .custom_tool_reference_param import CustomToolReferenceParam
from .hosted_tool_reference_param import HostedToolReferenceParam
from .function_tool_reference_param import FunctionToolReferenceParam
from .namespace_tool_reference_param import NamespaceToolReferenceParam

__all__ = ["ToolReferenceParam"]

ToolReferenceParam: TypeAlias = Union[
    FunctionToolReferenceParam,
    CustomToolReferenceParam,
    NamespaceToolReferenceParam,
    McpToolReferenceParam,
    HostedToolReferenceParam,
]
