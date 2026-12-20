# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ....._models import BaseModel
from ...token_usage import TokenUsage

__all__ = ["OutcomeEvaluation", "Error"]


class Error(BaseModel):
    code: str

    message: str


class OutcomeEvaluation(BaseModel):
    id: str

    error: Optional[Error] = None

    feedback: Optional[str] = None

    iteration: int

    outcome_id: str

    session_id: str

    status: Literal["queued", "in_progress", "completed", "interrupted", "failed"]

    turn_id: str

    usage: Optional[TokenUsage] = None
    """Tokens used by this evaluation alone, or null when unavailable."""

    verdict: Optional[Literal["pass", "needs_revision"]] = None
