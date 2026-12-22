# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Dict, Union, Iterable, Optional
from typing_extensions import Literal, Required, Annotated, TypeAlias, TypedDict

from ...._types import SequenceNotStr
from ...._utils import PropertyInfo
from ..agent_text_param import AgentTextParam
from ..agent_tool_param import AgentToolParam
from ..environment_param import EnvironmentParam
from ..hosted_skill_param import HostedSkillParam
from ..hosted_plugin_param import HostedPluginParam
from ..input_content_param import InputContentParam
from ..setup_command_param import SetupCommandParam
from ..agent_reasoning_param import AgentReasoningParam
from ..agent_session_input_param import AgentSessionInputParam
from ..hosted_environment_file_param import HostedEnvironmentFileParam
from ..agent_session_expiration_param import AgentSessionExpirationParam
from ..multi_agent_config_param_param import MultiAgentConfigParamParam
from ..agent_session_input_message_param import AgentSessionInputMessageParam

__all__ = [
    "SessionCreateParamsBase",
    "AccessPrograms",
    "Agent",
    "AgentCompaction",
    "AgentDefaultEnvironment",
    "AgentDefaultEnvironmentEnvironmentParamNone",
    "AgentDefaultEnvironmentEnvironmentParamOpenAIHosted",
    "AgentDefaultEnvironmentEnvironmentParamOpenAIHostedDesktop",
    "AgentDefaultEnvironmentEnvironmentParamOpenAIHostedNetwork",
    "AgentDefaultEnvironmentEnvironmentParamOpenAIHostedPackages",
    "AgentExperimental",
    "AgentMultiAgent",
    "AgentMultiAgentReplay",
    "InputUnionMember1SessionMessageParamUser",
    "InputUnionMember1SessionMessageParamDeveloper",
    "InputSessionMessageParamDeveloperContentSessionTextParamInputTextParts",
    "InputUnionMember1SessionMessageParamAssistant",
    "InputSessionMessageParamAssistantContentSessionTextParamInputTextParts",
    "InputSessionMessageParamAssistantContentAssistantTextParamOutputTextParts",
    "InputUnionMember1SessionFunctionParamFunctionCall",
    "InputUnionMember1SessionFunctionParamFunctionCallOutput",
    "PromptCacheOptions",
    "SpendControl",
    "StreamOptions",
    "SessionCreateParamsNonStreaming",
    "SessionCreateParamsStreaming",
]


class SessionCreateParamsBase(TypedDict, total=False):
    access_programs: AccessPrograms
    """Cyber access program for all turns in this session.

    Omit to use the model default.
    """

    agent: Agent
    """
    Pass an inline agent with a model, overrides alongside `agent_id`, or an edited
    agent returned by GET. Changes apply only to this session.
    """

    agent_id: str
    """The ID of an agent saved in your project or published by OpenAI.

    Omit `agent` to use its settings unchanged.
    """

    environment: EnvironmentParam
    """An execution environment or template for this session.

    Omit to use the agent's default environment. When overriding that default inline
    with the same type, omitted or null fields keep their saved values. Each
    supplied value replaces the whole field. Supply at most one of `environment` and
    `agent.default_environment`.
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

    input: Union[
        str,
        Iterable[
            Union[
                InputUnionMember1SessionMessageParamUser,
                InputUnionMember1SessionMessageParamDeveloper,
                InputUnionMember1SessionMessageParamAssistant,
                InputUnionMember1SessionFunctionParamFunctionCall,
                InputUnionMember1SessionFunctionParamFunctionCallOutput,
                AgentSessionInputMessageParam,
            ]
        ],
        None,
    ]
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


class AgentDefaultEnvironmentEnvironmentParamNone(TypedDict, total=False):
    """Run without a sandbox."""

    type: Required[Literal["none"]]
    """The type of the object. Always `none`."""


class AgentDefaultEnvironmentEnvironmentParamOpenAIHostedDesktop(TypedDict, total=False):
    """Desktop provisioning.

    Omission or null inherits the template setting, or defaults to disabled.
    """

    enabled: Required[bool]
    """Whether to provision the desktop and its browser proxy."""


class AgentDefaultEnvironmentEnvironmentParamOpenAIHostedNetwork(TypedDict, total=False):
    """Network access policy for the environment.

    If omitted, the API version determines whether network access is enabled or disabled.
    """

    access: Required[Literal["enabled", "disabled", "restricted"]]
    """The environment's network access mode.

    - `enabled` - Allows unrestricted network access.
    - `disabled` - Disables network access.
    - `restricted` - Applies the configured domain restrictions.
    """

    allowed_domains: Optional[SequenceNotStr[str]]
    """Domains the environment may access when network access is restricted."""

    blocked_domains: Optional[SequenceNotStr[str]]
    """Domains blocked for both executor and browser when access is restricted.

    A nonempty list requires `access: restricted` and cannot be combined with
    nonempty `allowed_domains`. Wildcard domains are not supported.
    """


class AgentDefaultEnvironmentEnvironmentParamOpenAIHostedPackages(TypedDict, total=False):
    """Packages to install in the environment. Defaults to empty package lists."""

    npm: Optional[SequenceNotStr[str]]
    """npm packages to install globally. Defaults to an empty list."""

    python: Optional[SequenceNotStr[str]]
    """Python packages to install. Defaults to an empty list."""

    system: Optional[SequenceNotStr[str]]
    """System packages to install. Defaults to an empty list."""


class AgentDefaultEnvironmentEnvironmentParamOpenAIHosted(TypedDict, total=False):
    """Provision a new OpenAI-hosted sandbox for each session."""

    type: Required[Literal["openai_hosted"]]
    """The type of the object. Always `openai_hosted`."""

    capability_directories: Optional[SequenceNotStr[str]]
    """Directories that contain capabilities exposed to the agent.

    Defaults to an empty list.
    """

    container_size: Optional[Literal["small", "medium", "large"]]
    """The container size.

    Omit or pass null to inherit the saved size or use the project default.
    """

    desktop: Optional[AgentDefaultEnvironmentEnvironmentParamOpenAIHostedDesktop]
    """Desktop provisioning.

    Omission or null inherits the template setting, or defaults to disabled.
    """

    env: Optional[Dict[str, str]]
    """Environment variables made available to the agent."""

    files: Optional[Iterable[HostedEnvironmentFileParam]]
    """Files available before the agent starts. Defaults to an empty list."""

    network: Optional[AgentDefaultEnvironmentEnvironmentParamOpenAIHostedNetwork]
    """Network access policy for the environment.

    If omitted, the API version determines whether network access is enabled or
    disabled.
    """

    packages: Optional[AgentDefaultEnvironmentEnvironmentParamOpenAIHostedPackages]
    """Packages to install in the environment. Defaults to empty package lists."""

    plugins: Optional[Iterable[HostedPluginParam]]
    """Plugins provided as inline ZIP archives. Defaults to an empty list."""

    setup_commands: Optional[Iterable[SetupCommandParam]]
    """Ordered, confidential setup commands. Command bodies are never returned."""

    skills: Optional[Iterable[HostedSkillParam]]
    """Skills referenced by ID or provided as inline ZIP archives.

    Defaults to an empty list.
    """


AgentDefaultEnvironment: TypeAlias = Union[
    AgentDefaultEnvironmentEnvironmentParamNone, AgentDefaultEnvironmentEnvironmentParamOpenAIHosted
]


class AgentExperimental(TypedDict, total=False):
    """Experimental settings to merge by key.

    Omitted settings keep their current values.
    """

    time_awareness: bool
    """Whether to give the model periodic current-time reminders.

    Omit to keep the current setting.
    """


class AgentMultiAgentReplay(TypedDict, total=False):
    """The resolved configuration for creating and coordinating subagents."""

    enabled: Required[bool]
    """Whether subagent tools are enabled. Defaults to false."""

    max_concurrent_subagents: Required[Optional[int]]
    """Maximum number of subagents that may run concurrently, or null when disabled.

    Defaults to 6 when enabled.
    """


AgentMultiAgent: TypeAlias = Union[MultiAgentConfigParamParam, AgentMultiAgentReplay]


class Agent(TypedDict, total=False):
    """
    Pass an inline agent with a model, overrides alongside `agent_id`, or an edited agent returned by GET. Changes apply only to this session.
    """

    id: str
    """The ID returned by GET.

    Include `object` and omit `agent_id` when using this form.
    """

    compaction: Optional[AgentCompaction]
    """Context compaction settings."""

    created_at: int
    """Ignored when passing an agent returned by GET."""

    default_environment: Optional[AgentDefaultEnvironment]
    """Settings for this session.

    Omit or pass null to use the agent's defaults. With the same environment type,
    omitted or null fields keep their saved values. Each supplied value replaces the
    whole field, including all packages or all environment variables. Changing the
    type replaces the whole environment.
    """

    experimental: AgentExperimental
    """Experimental settings to merge by key.

    Omitted settings keep their current values.
    """

    instructions: Optional[str]
    """Additional instructions appended to the agent's default base instructions.

    Omit to leave unchanged.
    """

    metadata: Dict[str, str]
    """Agent metadata is ignored. Pass session metadata at the top level."""

    model: str
    """The model to use for the agent. The requested model name is preserved."""

    multi_agent: Optional[AgentMultiAgent]
    """Configuration for creating and coordinating subagents."""

    name: Optional[str]
    """Ignored when passing an agent returned by GET."""

    object: Literal["agent"]
    """Always `agent` when passing an agent returned by GET."""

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

    updated_at: int
    """Ignored when passing an agent returned by GET."""


class InputUnionMember1SessionMessageParamUser(TypedDict, total=False):
    """A user message with text or structured content."""

    content: Required[Union[str, Iterable[InputContentParam]]]
    """The content of the message."""

    role: Required[Literal["user"]]
    """The type of the object. Always `user`."""

    type: Literal["message"]
    """The type of a message item."""


class InputSessionMessageParamDeveloperContentSessionTextParamInputTextParts(TypedDict, total=False):
    text: Required[str]

    type: Required[Literal["input_text"]]
    """The type of the object. Always `input_text`."""


class InputUnionMember1SessionMessageParamDeveloper(TypedDict, total=False):
    content: Required[Union[str, Iterable[InputSessionMessageParamDeveloperContentSessionTextParamInputTextParts]]]

    role: Required[Literal["developer"]]
    """The type of the object. Always `developer`."""

    type: Literal["message"]
    """The type of a message item."""


class InputSessionMessageParamAssistantContentSessionTextParamInputTextParts(TypedDict, total=False):
    text: Required[str]

    type: Required[Literal["input_text"]]
    """The type of the object. Always `input_text`."""


class InputSessionMessageParamAssistantContentAssistantTextParamOutputTextParts(TypedDict, total=False):
    text: Required[str]

    type: Required[Literal["output_text"]]
    """The type of the object. Always `output_text`."""


class InputUnionMember1SessionMessageParamAssistant(TypedDict, total=False):
    content: Required[
        Union[
            str,
            Iterable[InputSessionMessageParamAssistantContentSessionTextParamInputTextParts],
            Iterable[InputSessionMessageParamAssistantContentAssistantTextParamOutputTextParts],
        ]
    ]

    role: Required[Literal["assistant"]]
    """The type of the object. Always `assistant`."""

    phase: Optional[Literal["commentary", "final_answer"]]
    """The phase of an assistant message.

    - `commentary` - Commentary produced while the agent works.
    - `final_answer` - The agent's final answer.
    """

    type: Literal["message"]
    """The type of a message item."""


class InputUnionMember1SessionFunctionParamFunctionCall(TypedDict, total=False):
    """A historical call.

    If a result is supplied, it must follow the call and use its ID.
    """

    arguments: Required[str]

    call_id: Required[str]

    name: Required[str]

    type: Required[Literal["function_call"]]
    """The type of the object. Always `function_call`."""


class InputUnionMember1SessionFunctionParamFunctionCallOutput(TypedDict, total=False):
    call_id: Required[str]

    output: Required[str]

    type: Required[Literal["function_call_output"]]
    """The type of the object. Always `function_call_output`."""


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
