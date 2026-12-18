# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import Annotated, TypeAlias

from ..._utils import PropertyInfo
from .beta_mcp_tool_reference import BetaMcpToolReference
from .beta_custom_tool_reference import BetaCustomToolReference
from .beta_hosted_tool_reference import BetaHostedToolReference
from .beta_function_tool_reference import BetaFunctionToolReference
from .beta_namespace_tool_reference import BetaNamespaceToolReference

__all__ = ["BetaToolReference"]

BetaToolReference: TypeAlias = Annotated[
    Union[
        BetaFunctionToolReference,
        BetaCustomToolReference,
        BetaNamespaceToolReference,
        BetaMcpToolReference,
        BetaHostedToolReference,
    ],
    PropertyInfo(discriminator="type"),
]
