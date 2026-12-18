# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaMcpToolReferenceParam"]


class BetaMcpToolReferenceParam(TypedDict, total=False):
    server_label: Required[str]

    type: Required[Literal["mcp"]]

    name: str
    """The MCP method name. Omit it to select the entire server."""
