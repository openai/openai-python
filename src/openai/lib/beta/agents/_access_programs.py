from __future__ import annotations

from ...._utils import is_mapping
from ....types.beta.agent_session import AgentSession


def session_cyber_access_program(session: AgentSession) -> str | None:
    """Return the session's explicit cyber access program, or None for the model default."""
    # Keep the raw response in Pydantic extras so an omitted selection stays absent in model_dump().
    programs: object = getattr(session, "access_programs", None)
    cyber = programs.get("cyber") if is_mapping(programs) else getattr(programs, "cyber", None)
    return cyber if isinstance(cyber, str) else None
