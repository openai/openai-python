# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Dict, Union, Iterable, Optional
from typing_extensions import Literal, Required, Annotated, TypeAlias, TypedDict

from ..._types import SequenceNotStr
from ..._utils import PropertyInfo
from .agent_text_param import AgentTextParam
from .hosted_skill_param import HostedSkillParam
from .hosted_plugin_param import HostedPluginParam
from .setup_command_param import SetupCommandParam
from .agent_reasoning_param import AgentReasoningParam
from .multi_agent_config_param import MultiAgentConfigParam
from .persisted_agent_tool_param import PersistedAgentToolParam
from .hosted_environment_file_param import HostedEnvironmentFileParam

__all__ = [
    "AgentCreateParams",
    "Compaction",
    "DefaultEnvironment",
    "DefaultEnvironmentAgentEnvironmentParamNone",
    "DefaultEnvironmentAgentEnvironmentParamOpenAIHosted",
    "DefaultEnvironmentAgentEnvironmentParamOpenAIHostedDesktop",
    "DefaultEnvironmentAgentEnvironmentParamOpenAIHostedNetwork",
    "DefaultEnvironmentAgentEnvironmentParamOpenAIHostedPackages",
    "Experimental",
]


class AgentCreateParams(TypedDict, total=False):
    model: Required[str]
    """The model to use for the agent. The requested model name is preserved."""

    compaction: Optional[Compaction]
    """Context compaction settings."""

    default_environment: Optional[DefaultEnvironment]
    """The default environment for new sessions.

    Omit it to choose an environment at session creation.
    """

    experimental: Experimental
    """Experimental agent settings. All experimental features default to disabled."""

    instructions: Optional[str]
    """Additional instructions appended to the agent's default base instructions.

    Omit or set to null to add no custom instructions.
    """

    metadata: Optional[Dict[str, str]]
    """
    Up to 16 string key-value pairs, with keys up to 64 and values up to 512
    characters. Omission or null defaults to an empty map.
    """

    multi_agent: Optional[MultiAgentConfigParam]
    """Configuration for creating and coordinating subagents.

    Subagent tools are disabled by default.
    """

    name: Optional[str]
    """A human-readable name for the agent. Omission or null leaves the agent unnamed."""

    reasoning: Optional[AgentReasoningParam]
    """Configuration for model reasoning. Omission uses the model's default effort."""

    service_tier: Optional[Literal["auto", "default", "flex", "priority", "fast", "ultrafast"]]
    """The service tier used for model requests. Defaults to `auto`.

    - `auto` - Selects the service tier automatically.
    - `default` - Uses the default service tier.
    - `flex` - Uses the flex service tier.
    - `priority` - Uses the priority service tier.
    - `fast` - Uses the fast service tier.
    - `ultrafast` - Uses the ultrafast service tier.
    """

    text: Optional[AgentTextParam]
    """Configuration for generated text.

    Defaults to the `text` format and medium verbosity.
    """

    tools: Optional[Iterable[PersistedAgentToolParam]]
    """Tools available to the agent.

    Defaults to an empty list. The tool list must fit within 3 MiB (3,145,728 bytes)
    of compact UTF-8 JSON.
    """


class Compaction(TypedDict, total=False):
    """Context compaction settings."""

    async_: Annotated[Optional[bool], PropertyInfo(alias="async")]
    """Accepted for compatibility and ignored. Context compaction is always blocking."""


class DefaultEnvironmentAgentEnvironmentParamNone(TypedDict, total=False):
    """Run without a sandbox."""

    type: Required[Literal["none"]]
    """The type of the object. Always `none`."""


class DefaultEnvironmentAgentEnvironmentParamOpenAIHostedDesktop(TypedDict, total=False):
    """Desktop provisioning.

    Omission or null inherits the template setting, or defaults to disabled.
    """

    enabled: Required[bool]
    """Whether to provision the desktop and its browser proxy."""


class DefaultEnvironmentAgentEnvironmentParamOpenAIHostedNetwork(TypedDict, total=False):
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


class DefaultEnvironmentAgentEnvironmentParamOpenAIHostedPackages(TypedDict, total=False):
    """Packages to install in the environment. Defaults to empty package lists."""

    npm: Optional[SequenceNotStr[str]]
    """npm packages to install globally. Defaults to an empty list."""

    python: Optional[SequenceNotStr[str]]
    """Python packages to install. Defaults to an empty list."""

    system: Optional[SequenceNotStr[str]]
    """System packages to install. Defaults to an empty list."""


class DefaultEnvironmentAgentEnvironmentParamOpenAIHosted(TypedDict, total=False):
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

    desktop: Optional[DefaultEnvironmentAgentEnvironmentParamOpenAIHostedDesktop]
    """Desktop provisioning.

    Omission or null inherits the template setting, or defaults to disabled.
    """

    env: Optional[Dict[str, str]]
    """Environment variables made available to the agent."""

    files: Optional[Iterable[HostedEnvironmentFileParam]]
    """Files available before the agent starts. Defaults to an empty list."""

    network: Optional[DefaultEnvironmentAgentEnvironmentParamOpenAIHostedNetwork]
    """Network access policy for the environment.

    If omitted, the API version determines whether network access is enabled or
    disabled.
    """

    packages: Optional[DefaultEnvironmentAgentEnvironmentParamOpenAIHostedPackages]
    """Packages to install in the environment. Defaults to empty package lists."""

    plugins: Optional[Iterable[HostedPluginParam]]
    """Plugins provided as inline ZIP archives. Defaults to an empty list."""

    setup_commands: Optional[Iterable[SetupCommandParam]]
    """Ordered, confidential setup commands. Command bodies are never returned."""

    skills: Optional[Iterable[HostedSkillParam]]
    """Skills referenced by ID or provided as inline ZIP archives.

    Defaults to an empty list.
    """


DefaultEnvironment: TypeAlias = Union[
    DefaultEnvironmentAgentEnvironmentParamNone, DefaultEnvironmentAgentEnvironmentParamOpenAIHosted
]


class Experimental(TypedDict, total=False):
    """Experimental agent settings. All experimental features default to disabled."""

    time_awareness: bool
    """Whether to give the model periodic current-time reminders. Defaults to false."""
