# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from .beta_tool_update_param import BetaToolUpdateParam
from .beta_response_format_text_json_schema_config_param import BetaResponseFormatTextJSONSchemaConfigParam

__all__ = [
    "BetaResponseConfigurationUpdateItemParamParam",
    "Agent",
    "Reasoning",
    "ReasoningExperimental",
    "ReasoningExperimentalPersistent",
    "Text",
    "TextFormat",
    "TextFormatText",
]


class Agent(TypedDict, total=False):
    """The agent that produced this item."""

    agent_name: Required[str]
    """The canonical name of the agent that produced this item."""


class ReasoningExperimentalPersistent(TypedDict, total=False):
    """
    To enable persistent reasoning, set `deadline` to `"24h"`, enable the `clock` tool, and omit `reasoning.effort` or set it to null. Tool results and mid-turn instructions keep the existing deadline. A new user turn after a final answer starts another 24 hours.
    """

    deadline: Required[Literal["24h"]]
    """Allow up to 24 hours for the turn, including time spent waiting for tools.

    The `reasoning_deadline` item records the exact UTC cutoff.
    """


class ReasoningExperimental(TypedDict, total=False):
    persistent: ReasoningExperimentalPersistent
    """
    To enable persistent reasoning, set `deadline` to `"24h"`, enable the `clock`
    tool, and omit `reasoning.effort` or set it to null. Tool results and mid-turn
    instructions keep the existing deadline. A new user turn after a final answer
    starts another 24 hours.
    """


class Reasoning(TypedDict, total=False):
    """Update the reasoning settings."""

    effort: Optional[Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]]
    """
    The reasoning effort to use for subsequent responses until another configuration
    update replaces it.
    """

    experimental: ReasoningExperimental


class TextFormatText(TypedDict, total=False):
    """Default response format. Used to generate text responses."""

    type: Required[Literal["text"]]
    """The type of response format being defined. Always `text`."""


TextFormat: TypeAlias = Union[TextFormatText, BetaResponseFormatTextJSONSchemaConfigParam]


class Text(TypedDict, total=False):
    """The text output configuration for subsequent responses."""

    format: Required[TextFormat]
    """Use a JSON schema for structured output or text to return to plain text."""


class BetaResponseConfigurationUpdateItemParamParam(TypedDict, total=False):
    """An update to the conversation's response configuration.

    Supply one or more of
    `reasoning`, `text`, and `tools`. Each setting stays in effect until a later
    update changes it.
    """

    type: Required[Literal["configuration_update"]]
    """The item type. Always `configuration_update`."""

    id: Optional[str]
    """The unique ID of the configuration update item."""

    agent: Optional[Agent]
    """The agent that produced this item."""

    reasoning: Reasoning
    """Update the reasoning settings."""

    text: Text
    """The text output configuration for subsequent responses."""

    tools: BetaToolUpdateParam
    """
    On supported models, change which tools are available from this point in the
    conversation. Use `add` or `remove`, or both for different tools. Use `replace`
    on its own. For an existing MCP server, use references to enable or disable
    methods. To change the server configuration, declare a new `server_label`. Keep
    the top-level `tools` and earlier input items unchanged so the API can reuse the
    cached prompt prefix.
    """
