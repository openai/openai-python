# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Dict, Iterable, Optional
from typing_extensions import Literal, Required, TypedDict

from ...._types import SequenceNotStr
from ..agent_tool_param import AgentToolParam
from ..agent_session_expiration_param import AgentSessionExpirationParam

__all__ = ["SessionUpdateParams", "AccessPrograms", "Agent", "AgentReasoning", "PromptCacheOptions", "SpendControl"]


class SessionUpdateParams(TypedDict, total=False):
    access_programs: Optional[AccessPrograms]
    """Cyber program for subsequent turns. Send null to restore the model default."""

    agent: Agent
    """Agent settings to update on this session. Omitted fields stay unchanged."""

    expires_after: Optional[AgentSessionExpirationParam]
    """Inactivity timeout.

    Send null to disable expiration. If session expiration is unavailable, omit this
    field. Even null is rejected.
    """

    metadata: Optional[Dict[str, str]]
    """Replaces all metadata.

    Omit to leave unchanged, or pass null or {} to clear it. Up to 16 string
    key-value pairs, with keys up to 64 and values up to 512 characters.
    """

    prompt_cache_options: Optional[PromptCacheOptions]
    """Default prompt cache lifetime for future turns.

    Send null to clear the session default.
    """

    review: Literal["none", "auto_review"]
    """Default action review for new root turns.

    Existing turns and their subagents keep their review mode.

    - `none` - Keep the existing execution behavior without automatic action review.
    - `auto_review` - Review eligible actions automatically. Deny manual approval
      fallbacks.
    """

    spend_control: Optional[SpendControl]
    """
    Omit to retain the limit; null or a null limit removes it without resetting
    spend.
    """

    vault_ids: Optional[SequenceNotStr[str]]
    """Replaces the session's referenced vaults.

    Omit to retain them; null or [] clears them.
    """


class AccessPrograms(TypedDict, total=False):
    """Cyber program for subsequent turns. Send null to restore the model default."""

    cyber: Optional[Literal["standard", "daybreak_blue", "daybreak_red"]]
    """Cyber access program for subsequent turns.

    Omit to keep the current selection or send null to restore the model default.
    """


class AgentReasoning(TypedDict, total=False):
    """Reasoning settings to update. Omit to keep the current effort."""

    effort: Optional[Literal["none", "minimal", "low", "medium", "high", "xhigh", "max", "persistent"]]
    """Omit to keep the current effort. Null selects the model's default effort."""


class Agent(TypedDict, total=False):
    """Agent settings to update on this session. Omitted fields stay unchanged."""

    model: str
    """The model for subsequent turns. Omit to keep the current model."""

    reasoning: AgentReasoning
    """Reasoning settings to update. Omit to keep the current effort."""

    service_tier: Optional[Literal["auto", "default", "flex", "priority", "fast", "ultrafast"]]
    """Omit to keep the current tier. Null resets it to auto.

    - `auto` - Selects the service tier automatically.
    - `default` - Uses the default service tier.
    - `flex` - Uses the flex service tier.
    - `priority` - Uses the priority service tier.
    - `fast` - Uses the fast service tier.
    - `ultrafast` - Uses the ultrafast service tier.
    """

    tools: Optional[Iterable[AgentToolParam]]
    """Replaces the session tools.

    Functions and MCP servers change on the next model call. Built-in tools change
    by the next turn. Omit to keep the current tools, or pass null or an empty array
    to clear them.
    """


class PromptCacheOptions(TypedDict, total=False):
    """Default prompt cache lifetime for future turns.

    Send null to clear the session default.
    """

    ttl: Literal["30m", "12h"]
    """Minimum lifetime for new prompt cache entries. Defaults to 30 minutes."""


class SpendControl(TypedDict, total=False):
    """
    Omit to retain the limit; null or a null limit removes it without resetting spend.
    """

    limit: Required[Optional[int]]
    """Positive USD cents, or null to remove the limit."""
