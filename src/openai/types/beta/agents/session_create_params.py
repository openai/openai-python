# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Dict, Union, Iterable, Optional
from typing_extensions import Literal, Required, Annotated, TypedDict

from ...._types import SequenceNotStr
from ...._utils import PropertyInfo
from ..agent_text_param import AgentTextParam
from ..agent_tool_param import AgentToolParam
from ..environment_param import EnvironmentParam
from ..agent_reasoning_param import AgentReasoningParam
from ..multi_agent_config_param import MultiAgentConfigParam
from ..agent_session_input_param import AgentSessionInputParam
from ..agent_session_expiration_param import AgentSessionExpirationParam
from ..agent_session_input_message_param import AgentSessionInputMessageParam

__all__ = [
    "SessionCreateParamsBase",
    "AccessPrograms",
    "Agent",
    "AgentCompaction",
    "AgentExperimental",
    "PromptCacheOptions",
    "SpendControl",
    "StreamOptions",
    "SessionCreateParamsNonStreaming",
    "SessionCreateParamsStreaming",
]


class SessionCreateParamsBase(TypedDict, total=False):
    environment: Required[EnvironmentParam]
    """An inline execution environment or a reference to an environment template."""

    access_programs: AccessPrograms
    """Cyber access program for all turns in this session.

    Omit to use the model default.
    """

    agent: Agent
    """Agent configuration.

    With `agent_id`, supplied fields override the saved agent for this session.
    Without `agent_id`, `model` is required.
    """

    agent_id: str
    """The ID of a saved reusable agent.

    Omit `agent` to use its configuration unchanged.
    """

    events: Optional[Iterable[AgentSessionInputParam]]
    """
    Initial events may contain a set_outcome command, a message, or both in that
    order. Supply a message in either input or events, never both.
    """

    expires_after: Optional[AgentSessionExpirationParam]
    """Inactivity timeout.

    Send null to disable expiration. If session expiration is unavailable, omit this
    field. Even null is rejected.
    """

    input: Union[str, Iterable[AgentSessionInputMessageParam], None]
    """Initial input to submit when the session is created.

    A string is shorthand for a single user message. Required when
    `environment.type` is `none`, or when `stream` is `true` for an environment that
    is not `self_hosted`; optional for self-hosted and non-streaming execution
    environments.
    """

    metadata: Optional[Dict[str, str]]
    """
    Up to 16 string key-value pairs, with keys up to 64 and values up to 512
    characters. Omission or null defaults to an empty map.
    """

    prompt_cache_options: Optional[PromptCacheOptions]
    """Default prompt cache lifetime for turns in this session.

    Omit to use the model default.
    """

    review: Literal["none", "auto_review"]
    """Action review mode. Omit to use none.

    - `none` - Keep the existing execution behavior without automatic action review.
    - `auto_review` - Review eligible actions automatically. Deny manual approval
      fallbacks.
    """

    spend_control: Optional[SpendControl]
    """Optional spending limit in USD cents.

    Omission or null creates an unlimited session.
    """

    stream_options: StreamOptions
    """Options for the event stream. Only allowed when `stream` is `true`."""

    vault_ids: Optional[SequenceNotStr[str]]
    """The IDs of vaults made available to the session."""


class AccessPrograms(TypedDict, total=False):
    """Cyber access program for all turns in this session.

    Omit to use the model default.
    """

    cyber: Literal["standard", "daybreak_blue", "daybreak_red"]
    """Selects a cyber access program compatible with the model.

    Daybreak requires access to the selected tier. Omit to use the model default.
    """


class AgentCompaction(TypedDict, total=False):
    """Context compaction settings."""

    async_: Annotated[Optional[bool], PropertyInfo(alias="async")]
    """Accepted for compatibility and ignored. Context compaction is always blocking."""


class AgentExperimental(TypedDict, total=False):
    """Experimental settings to merge by key.

    Omitted settings keep their current values.
    """

    time_awareness: bool
    """Whether to give the model periodic current-time reminders.

    Omit to keep the current setting.
    """


class Agent(TypedDict, total=False):
    """Agent configuration.

    With `agent_id`, supplied fields override the saved agent for this session. Without `agent_id`, `model` is required.
    """

    compaction: Optional[AgentCompaction]
    """Context compaction settings."""

    experimental: AgentExperimental
    """Experimental settings to merge by key.

    Omitted settings keep their current values.
    """

    instructions: Optional[str]
    """Additional instructions appended to the agent's default base instructions.

    Omit to leave unchanged.
    """

    model: str
    """The model to use for the agent. The requested model name is preserved."""

    multi_agent: Optional[MultiAgentConfigParam]
    """Configuration for creating and coordinating subagents."""

    reasoning: Optional[AgentReasoningParam]
    """Configuration for model reasoning.

    Omit to keep the current settings; pass `null` to reset to the model's default
    effort.
    """

    service_tier: Optional[Literal["auto", "default", "flex", "priority", "fast", "ultrafast"]]
    """The service tier used for model requests.

    - `auto` - Selects the service tier automatically.
    - `default` - Uses the default service tier.
    - `flex` - Uses the flex service tier.
    - `priority` - Uses the priority service tier.
    - `fast` - Uses the fast service tier.
    - `ultrafast` - Uses the ultrafast service tier.
    """

    text: Optional[AgentTextParam]
    """Configuration for text generated by the agent."""

    tools: Optional[Iterable[AgentToolParam]]
    """Tools available to the agent.

    Omit to inherit, or pass null to clear them. The resolved tool list must fit
    within 8 MiB (8,388,608 bytes) of compact UTF-8 JSON.
    """


class PromptCacheOptions(TypedDict, total=False):
    """Default prompt cache lifetime for turns in this session.

    Omit to use the model default.
    """

    ttl: Literal["30m", "12h"]
    """Minimum lifetime for new prompt cache entries. Defaults to 30 minutes."""


class SpendControl(TypedDict, total=False):
    """Optional spending limit in USD cents.

    Omission or null creates an unlimited session.
    """

    limit: Required[Optional[int]]
    """Positive USD cents, or null to remove the limit."""


class StreamOptions(TypedDict, total=False):
    """Options for the event stream. Only allowed when `stream` is `true`."""

    include_obfuscation: bool
    """Whether to include obfuscation padding in events on this connection.

    Defaults to `true`.
    """


class SessionCreateParamsNonStreaming(SessionCreateParamsBase, total=False):
    stream: Literal[False]
    """Whether to stream session events as server-sent events. Defaults to `false`."""


class SessionCreateParamsStreaming(SessionCreateParamsBase):
    stream: Required[Literal[True]]
    """Whether to stream session events as server-sent events. Defaults to `false`."""


SessionCreateParams = Union[SessionCreateParamsNonStreaming, SessionCreateParamsStreaming]
