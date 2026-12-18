# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from ..._utils import PropertyInfo
from ..._models import BaseModel
from .tool_update import ToolUpdate
from ..shared.reasoning_effort import ReasoningEffort
from ..shared.response_format_text import ResponseFormatText
from .response_format_text_json_schema_config import ResponseFormatTextJSONSchemaConfig

__all__ = [
    "ResponseConfigurationUpdateItemParam",
    "Reasoning",
    "ReasoningExperimental",
    "ReasoningExperimentalPersistent",
    "Text",
    "TextFormat",
]


class ReasoningExperimentalPersistent(BaseModel):
    """
    To enable persistent reasoning, set `deadline` to `"24h"`, enable the `clock` tool, and omit `reasoning.effort` or set it to null. Tool results and mid-turn instructions keep the existing deadline. A new user turn after a final answer starts another 24 hours.
    """

    deadline: Literal["24h"]
    """Allow up to 24 hours for the turn, including time spent waiting for tools.

    The `reasoning_deadline` item records the exact UTC cutoff.
    """


class ReasoningExperimental(BaseModel):
    persistent: Optional[ReasoningExperimentalPersistent] = None
    """
    To enable persistent reasoning, set `deadline` to `"24h"`, enable the `clock`
    tool, and omit `reasoning.effort` or set it to null. Tool results and mid-turn
    instructions keep the existing deadline. A new user turn after a final answer
    starts another 24 hours.
    """


class Reasoning(BaseModel):
    """Update the reasoning settings."""

    effort: Optional[ReasoningEffort] = None
    """
    The reasoning effort to use for subsequent responses until another configuration
    update replaces it.
    """

    experimental: Optional[ReasoningExperimental] = None


TextFormat: TypeAlias = Annotated[
    Union[ResponseFormatText, ResponseFormatTextJSONSchemaConfig], PropertyInfo(discriminator="type")
]


class Text(BaseModel):
    """The text output configuration for subsequent responses."""

    format: TextFormat
    """Use a JSON schema for structured output or text to return to plain text."""


class ResponseConfigurationUpdateItemParam(BaseModel):
    """An update to the conversation's response configuration.

    Supply one or more of
    `reasoning`, `text`, and `tools`. Each setting stays in effect until a later
    update changes it.
    """

    type: Literal["configuration_update"]
    """The item type. Always `configuration_update`."""

    id: Optional[str] = None
    """The unique ID of the configuration update item."""

    reasoning: Optional[Reasoning] = None
    """Update the reasoning settings."""

    text: Optional[Text] = None
    """The text output configuration for subsequent responses."""

    tools: Optional[ToolUpdate] = None
    """
    On supported models, change which tools are available from this point in the
    conversation. Use `add` or `remove`, or both for different tools. Use `replace`
    on its own. For an existing MCP server, use references to enable or disable
    methods. To change the server configuration, declare a new `server_label`. Keep
    the top-level `tools` and earlier input items unchanged so the API can reuse the
    cached prompt prefix.
    """
