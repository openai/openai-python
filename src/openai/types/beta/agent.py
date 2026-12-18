# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Dict, List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from pydantic import Field as FieldInfo

from ..._utils import PropertyInfo
from ..._models import BaseModel
from .agent_text import AgentText
from .agent_reasoning import AgentReasoning
from .multi_agent_config import MultiAgentConfig
from .persisted_agent_tool import PersistedAgentTool

__all__ = [
    "Agent",
    "Compaction",
    "DefaultEnvironment",
    "DefaultEnvironmentAgentEnvironmentResourceNone",
    "DefaultEnvironmentAgentEnvironmentResourceOpenAIHosted",
    "DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedDesktop",
    "DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedNetwork",
    "DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedPackages",
    "DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedSetupCommand",
    "DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedSkill",
    "Experimental",
]


class Compaction(BaseModel):
    """The effective context compaction settings."""

    async_: bool = FieldInfo(alias="async")
    """Always false. Context compaction is blocking."""


class DefaultEnvironmentAgentEnvironmentResourceNone(BaseModel):
    """Sessions run without a sandbox."""

    type: Literal["none"]
    """The type of the object. Always `none`."""


class DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedDesktop(BaseModel):
    """Desktop provisioning, when configured."""

    enabled: bool
    """Whether the environment provisions a desktop and browser proxy."""


class DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedNetwork(BaseModel):
    """Network access after setup, or null to use the session default."""

    access: Literal["enabled", "disabled", "restricted"]
    """The environment's network access mode.

    - `enabled` - Allows unrestricted network access.
    - `disabled` - Disables network access.
    - `restricted` - Applies the configured domain restrictions.
    """

    allowed_domains: List[str]
    """Domains the environment may access when network access is restricted."""


class DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedPackages(BaseModel):
    """Packages installed before setup commands run."""

    npm: List[str]
    """npm packages installed globally in the environment."""

    python: List[str]
    """Python packages installed in the environment."""

    system: List[str]
    """System packages installed in the environment."""


class DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedSetupCommand(BaseModel):
    """A setup command published by OpenAI."""

    command: str
    """The shell command to execute."""

    cwd: Optional[str] = None
    """The working directory, or null to use the default of `/workspace`."""


class DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedSkill(BaseModel):
    """A project skill or a skill published by OpenAI."""

    skill_id: str
    """The referenced skill ID."""

    type: Literal["skill_reference"]
    """The type of the object. Always `skill_reference`."""

    version: Optional[str] = None
    """A version number, `latest`, or null to use the default version."""


class DefaultEnvironmentAgentEnvironmentResourceOpenAIHosted(BaseModel):
    """Sessions start in a fresh OpenAI-hosted sandbox."""

    container_size: Optional[Literal["small", "medium", "large"]] = None
    """The CPU and memory tier, or null to use the project default."""

    desktop: Optional[DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedDesktop] = None
    """Desktop provisioning, when configured."""

    network: Optional[DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedNetwork] = None
    """Network access after setup, or null to use the session default."""

    packages: DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedPackages
    """Packages installed before setup commands run."""

    setup_commands: Optional[List[DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedSetupCommand]] = None
    """
    All setup commands for an agent published by OpenAI, or null for a project
    agent.
    """

    type: Literal["openai_hosted"]
    """The type of the object. Always `openai_hosted`."""

    skills: Optional[List[DefaultEnvironmentAgentEnvironmentResourceOpenAIHostedSkill]] = None
    """Skill references in order, or null if any skill uses a private inline archive."""


DefaultEnvironment: TypeAlias = Annotated[
    Union[DefaultEnvironmentAgentEnvironmentResourceNone, DefaultEnvironmentAgentEnvironmentResourceOpenAIHosted, None],
    PropertyInfo(discriminator="type"),
]


class Experimental(BaseModel):
    """The effective experimental settings for the agent."""

    time_awareness: bool
    """Whether the model receives periodic current-time reminders."""


class Agent(BaseModel):
    """A reusable agent saved in your project or published by OpenAI."""

    id: str
    """The ID of the reusable agent."""

    created_at: int
    """The Unix timestamp, in seconds, when the agent was created."""

    instructions: Optional[str] = None
    """Custom instructions appended to the agent's default base instructions."""

    metadata: Dict[str, str]
    """Custom string key-value pairs attached to the agent."""

    model: str
    """The requested model name used for inference."""

    multi_agent: MultiAgentConfig
    """The resolved configuration for creating and coordinating subagents."""

    name: Optional[str] = None
    """A human-readable name for the agent, or null if it is unnamed."""

    object: Literal["agent"]
    """The object type. Always `agent`."""

    reasoning: AgentReasoning
    """
    The resolved reasoning configuration, including the model default for an omitted
    effort.
    """

    service_tier: Literal["auto", "default", "flex", "priority", "fast", "ultrafast"]
    """The resolved service-tier policy used for model requests."""

    text: AgentText
    """The resolved configuration for text generated by the agent."""

    tools: List[PersistedAgentTool]
    """Tools available to the agent."""

    updated_at: int
    """The Unix timestamp, in seconds, when the agent was last updated."""

    compaction: Optional[Compaction] = None
    """The effective context compaction settings."""

    default_environment: Optional[DefaultEnvironment] = None
    """The agent's default environment, or null if no default is saved."""

    experimental: Optional[Experimental] = None
    """The effective experimental settings for the agent."""
