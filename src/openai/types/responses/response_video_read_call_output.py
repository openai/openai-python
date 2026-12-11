# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union, Optional
from typing_extensions import Literal, TypeAlias

from ..._models import BaseModel
from .response_video_media import ResponseVideoMedia

__all__ = ["ResponseVideoReadCallOutput", "Output"]

Output: TypeAlias = Union[ResponseVideoMedia, str]


class ResponseVideoReadCallOutput(BaseModel):
    """Frames, audio, or a diagnostic returned in response to a video read call."""

    id: str

    call_id: str

    execution: Literal["client", "server"]

    status: Literal["in_progress", "completed", "incomplete"]

    type: Literal["video_read_call_output"]

    output: Optional[Output] = None
    """Timestamped frames and audio for a requested video interval."""
