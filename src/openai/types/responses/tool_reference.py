# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import Annotated, TypeAlias

from ..._utils import PropertyInfo
from .mcp_tool_reference import McpToolReference
from .custom_tool_reference import CustomToolReference
from .hosted_tool_reference import HostedToolReference
from .function_tool_reference import FunctionToolReference
from .namespace_tool_reference import NamespaceToolReference

__all__ = ["ToolReference"]

ToolReference: TypeAlias = Annotated[
    Union[FunctionToolReference, CustomToolReference, NamespaceToolReference, McpToolReference, HostedToolReference],
    PropertyInfo(discriminator="type"),
]
