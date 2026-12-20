# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .beta_mcp_tool_reference_param import BetaMcpToolReferenceParam
from .beta_custom_tool_reference_param import BetaCustomToolReferenceParam
from .beta_hosted_tool_reference_param import BetaHostedToolReferenceParam
from .beta_function_tool_reference_param import BetaFunctionToolReferenceParam
from .beta_namespace_tool_reference_param import BetaNamespaceToolReferenceParam

__all__ = ["BetaToolReferenceParam"]

BetaToolReferenceParam: TypeAlias = Union[
    BetaFunctionToolReferenceParam,
    BetaCustomToolReferenceParam,
    BetaNamespaceToolReferenceParam,
    BetaMcpToolReferenceParam,
    BetaHostedToolReferenceParam,
]
