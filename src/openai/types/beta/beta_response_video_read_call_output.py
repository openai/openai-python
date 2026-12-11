# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union, Optional
from typing_extensions import Literal, TypeAlias

from ..._models import BaseModel
from .beta_response_video_media import BetaResponseVideoMedia

__all__ = ["BetaResponseVideoReadCallOutput", "Agent", "Output"]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


Output: TypeAlias = Union[BetaResponseVideoMedia, str]


class BetaResponseVideoReadCallOutput(BaseModel):
    """Frames, audio, or a diagnostic returned in response to a video read call."""

    id: str

    call_id: str

    execution: Literal["client", "server"]

    status: Literal["in_progress", "completed", "incomplete"]

    type: Literal["video_read_call_output"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""

    output: Optional[Output] = None
    """Timestamped frames and audio for a requested video interval."""
