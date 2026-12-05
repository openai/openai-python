# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Dict, Union, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from ..._types import SequenceNotStr
from .persisted_mcp_transport_param import PersistedMcpTransportParam

__all__ = [
    "PersistedAgentToolParam",
    "PersistedAgentToolConfigParamFunction",
    "PersistedAgentToolConfigParamToolSearch",
    "PersistedAgentToolConfigParamProgrammaticToolCalling",
    "PersistedAgentToolConfigParamMcp",
    "PersistedAgentToolConfigParamWebSearch",
    "PersistedAgentToolConfigParamWebSearchLocation",
    "PersistedAgentToolConfigParamComputerUse",
    "PersistedAgentToolConfigParamAutomations",
    "PersistedAgentToolConfigParamMemory",
    "PersistedAgentToolConfigParamHistory",
]

_PersistedAgentToolConfigParamFunctionReservedKeywords = TypedDict(
    "_PersistedAgentToolConfigParamFunctionReservedKeywords",
    {
        "async": bool,
    },
    total=False,
)


class PersistedAgentToolConfigParamFunction(_PersistedAgentToolConfigParamFunctionReservedKeywords, total=False):
    """A function defined by the application."""

    description: Required[str]
    """A description of what the function does."""

    name: Required[str]
    """The name of the function."""

    parameters: Required[Dict[str, object]]
    """A JSON Schema object describing the function's arguments."""

    type: Required[Literal["function"]]
    """The type of the object. Always `function`."""

    defer_loading: bool
    """Whether this function is deferred and discovered through tool search.

    Defaults to `false`.
    """


class PersistedAgentToolConfigParamToolSearch(TypedDict, total=False):
    """Discovers deferred function tools and loads them into the model context."""

    type: Required[Literal["tool_search"]]
    """The type of the object. Always `tool_search`."""


class PersistedAgentToolConfigParamProgrammaticToolCalling(TypedDict, total=False):
    """Enables calling tools from model-generated code."""

    type: Required[Literal["programmatic_tool_calling"]]
    """The type of the object. Always `programmatic_tool_calling`."""

    enabled: bool
    """Whether tools can be called from model-generated code. Defaults to `true`."""


class PersistedAgentToolConfigParamMcp(TypedDict, total=False):
    """Tools provided by a remote MCP server without stored credentials."""

    server_label: Required[str]
    """A label used to identify the MCP server in tool calls."""

    transport: Required[PersistedMcpTransportParam]
    """The credential-free transport used to connect to the MCP server."""

    type: Required[Literal["mcp"]]
    """The type of the object. Always `mcp`."""

    allowed_tools: Optional[SequenceNotStr[str]]
    """The MCP tools the agent may call. All server tools are allowed when omitted."""

    connection_origin: Optional[Literal["service", "environment"]]
    """Selects where outbound MCP HTTP connections originate.

    - `service` - Uses the Managed Agents service network.
    - `environment` - Uses the session's execution environment.
    """

    credential_id: Optional[str]
    """The vault credential selected for this MCP server.

    Optional when exactly one attached credential matches the server URL.
    """

    request_metadata: Optional[Dict[str, object]]
    """Metadata included with requests to this MCP server."""

    required: bool
    """Whether this MCP server must initialize before the first turn.

    Defaults to `false`.
    """


class PersistedAgentToolConfigParamWebSearchLocation(TypedDict, total=False):
    """Approximate location used to localize search results."""

    city: Optional[str]
    """The city name."""

    country: Optional[str]
    """The two-letter ISO country code, such as `US`."""

    region: Optional[str]
    """The region or state name."""

    timezone: Optional[str]
    """The IANA timezone, such as `America/Los_Angeles`."""


class PersistedAgentToolConfigParamWebSearch(TypedDict, total=False):
    """Web search."""

    type: Required[Literal["web_search"]]
    """The type of the object. Always `web_search`."""

    allowed_domains: Optional[SequenceNotStr[str]]
    """Domains the search may include."""

    context_size: Optional[Literal["low", "medium", "high"]]
    """The amount of search context made available to the model. Defaults to `medium`."""

    location: Optional[PersistedAgentToolConfigParamWebSearchLocation]
    """Approximate location used to localize search results."""

    mode: Optional[Literal["disabled", "cached", "live"]]
    """The source used for web search results. Defaults to `live`.

    - `disabled` - Disables web search.
    - `cached` - Uses cached search results.
    - `live` - Searches the live web.
    """


class PersistedAgentToolConfigParamComputerUse(TypedDict, total=False):
    """Browser use in an OpenAI-hosted session."""

    type: Required[Literal["computer_use"]]
    """The type of the object. Always `computer_use`."""

    include_screenshots: bool
    """Whether computer tool outputs include screenshots. Defaults to `false`."""


class PersistedAgentToolConfigParamAutomations(TypedDict, total=False):
    """Lets the agent manage its own scheduled wakeups."""

    type: Required[Literal["automations"]]
    """The type of the object. Always `automations`."""


class PersistedAgentToolConfigParamMemory(TypedDict, total=False):
    """Enables notes in a project-owned memory store."""

    type: Required[Literal["memory"]]
    """The type of the object. Always `memory`."""

    instructions: Optional[str]
    """Additional instructions for this memory store."""

    store_id: Optional[str]
    """
    Share an existing store in this project, or omit to create a store for the
    session.
    """


class PersistedAgentToolConfigParamHistory(TypedDict, total=False):
    """Search, list, and read indexed session history."""

    type: Required[Literal["history"]]
    """The type of the object. Always `history`."""

    store_id: Optional[str]
    """Reuse a project-owned history store, or omit to create one."""


PersistedAgentToolParam: TypeAlias = Union[
    PersistedAgentToolConfigParamFunction,
    PersistedAgentToolConfigParamToolSearch,
    PersistedAgentToolConfigParamProgrammaticToolCalling,
    PersistedAgentToolConfigParamMcp,
    PersistedAgentToolConfigParamWebSearch,
    PersistedAgentToolConfigParamComputerUse,
    PersistedAgentToolConfigParamAutomations,
    PersistedAgentToolConfigParamMemory,
    PersistedAgentToolConfigParamHistory,
]
