# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel
from .beta_response_content_part_buffer_audio import BetaResponseContentPartBufferAudio

__all__ = ["BetaResponseContentPartBufferCreatedEvent"]


class BetaResponseContentPartBufferCreatedEvent(BaseModel):
    """Acknowledges buffer creation and reports its expiration time."""

    buffer_id: str
    """The buffer identifier, scoped to this WebSocket connection and lane."""

    content: BetaResponseContentPartBufferAudio
    """Declares the format of the audio that will be appended to a buffer.

    Encoded chunks must concatenate into a single valid file; raw chunks must
    concatenate into valid samples in the declared format.
    """

    expires_at: int
    """Unix timestamp in seconds when this unused buffer expires."""

    type: Literal["content_part_buffer.created"]

    stream_id: Optional[str] = None
    """The WebSocket lane. Omit this field to use the default lane."""
