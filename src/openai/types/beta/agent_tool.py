# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Dict, List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from pydantic import Field as FieldInfo

from ..._utils import PropertyInfo
from ..._models import BaseModel
from .mcp_transport import McpTransport

__all__ = [
    "AgentTool",
    "AgentToolResourceFunction",
    "AgentToolResourceProgrammaticToolCalling",
    "AgentToolResourceMcp",
    "AgentToolResourceWebSearch",
    "AgentToolResourceWebSearchLocation",
    "AgentToolResourceComputerUse",
    "AgentToolResourceAutomations",
    "AgentToolResourceMemory",
    "AgentToolResourceHistory",
]


class AgentToolResourceFunction(BaseModel):
    """A function defined by the application."""

    defer_loading: bool
    """Whether the function is deferred and discovered through tool search."""

    description: str
    """A description of what the function does."""

    name: str
    """The name of the function."""

    parameters: Dict[str, object]
    """A JSON Schema object describing the function's arguments."""

    type: Literal["function"]
    """The type of the object. Always `function`."""

    async_: Optional[bool] = FieldInfo(alias="async", default=None)
    """Whether the agent continues without waiting for the function result."""


class AgentToolResourceProgrammaticToolCalling(BaseModel):
    """Enables calling tools from model-generated code."""

    enabled: bool
    """Whether tools can be called from model-generated code."""

    type: Literal["programmatic_tool_calling"]
    """The type of the object. Always `programmatic_tool_calling`."""


class AgentToolResourceMcp(BaseModel):
    """Tools provided by a remote MCP server."""

    allowed_tools: Optional[List[str]] = None
    """The MCP tools the agent may call."""

    connection_origin: Literal["service", "environment"]
    """Where outbound MCP HTTP connections originate."""

    credential_id: Optional[str] = None
    """The attached vault credential selected for this MCP server, if any.

    Optional when exactly one attached credential matches the server URL.
    """

    request_metadata: Dict[str, object]
    """Metadata included with requests to this MCP server."""

    required: bool
    """Whether this MCP server must initialize before the first turn."""

    server_label: str
    """A label used to identify the MCP server in tool calls."""

    transport: McpTransport
    """The transport used to connect to the MCP server."""

    type: Literal["mcp"]
    """The type of the object. Always `mcp`."""


class AgentToolResourceWebSearchLocation(BaseModel):
    """Approximate location used to localize search results, if provided."""

    city: Optional[str] = None
    """The city name."""

    country: Optional[str] = None
    """The two-letter ISO country code, such as `US`."""

    region: Optional[str] = None
    """The region or state name."""

    timezone: Optional[str] = None
    """The IANA timezone, such as `America/Los_Angeles`."""


class AgentToolResourceWebSearch(BaseModel):
    """Web search."""

    allowed_domains: Optional[List[str]] = None
    """Allowed search domains, or `null` when the search is unrestricted."""

    context_size: Literal["low", "medium", "high"]
    """The amount of search context made available to the model. Defaults to `medium`."""

    location: Optional[AgentToolResourceWebSearchLocation] = None
    """Approximate location used to localize search results, if provided."""

    mode: Literal["disabled", "cached", "live"]
    """The source used for web search results."""

    type: Literal["web_search"]
    """The type of the object. Always `web_search`."""


class AgentToolResourceComputerUse(BaseModel):
    """Browser use in an OpenAI-hosted session."""

    include_screenshots: bool
    """Whether computer tool outputs include screenshots."""

    type: Literal["computer_use"]
    """The type of the object. Always `computer_use`."""


class AgentToolResourceAutomations(BaseModel):
    """Lets the agent manage its own scheduled wakeups."""

    type: Literal["automations"]
    """The type of the object. Always `automations`."""


class AgentToolResourceMemory(BaseModel):
    """Enables notes in a project-owned memory store."""

    instructions: Optional[str] = None
    """Additional instructions for this memory store."""

    store_id: Optional[str] = None
    """
    Share an existing store in this project, or omit to create a store for the
    session.
    """

    type: Literal["memory"]
    """The type of the object. Always `memory`."""

    memory_store_id: Optional[str] = None
    """Deprecated response alias for `store_id`."""


class AgentToolResourceHistory(BaseModel):
    """Search, list, and read indexed session history."""

    store_id: Optional[str] = None

    type: Literal["history"]
    """The type of the object. Always `history`."""


AgentTool: TypeAlias = Annotated[
    Union[
        AgentToolResourceFunction,
        AgentToolResourceProgrammaticToolCalling,
        AgentToolResourceMcp,
        AgentToolResourceWebSearch,
        AgentToolResourceComputerUse,
        AgentToolResourceAutomations,
        AgentToolResourceMemory,
        AgentToolResourceHistory,
    ],
    PropertyInfo(discriminator="type"),
]
