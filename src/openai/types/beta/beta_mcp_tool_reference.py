# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaMcpToolReference"]


class BetaMcpToolReference(BaseModel):
    server_label: str

    type: Literal["mcp"]

    name: Optional[str] = None
    """The MCP method name. Omit it to select the entire server."""
