# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel
from .beta_response_content_part_buffer_audio import BetaResponseContentPartBufferAudio

__all__ = ["BetaResponseContentPartBufferCreateEvent"]


class BetaResponseContentPartBufferCreateEvent(BaseModel):
    """Create a temporary audio buffer on this connection and lane.

    Declare the actual
    source format and wait for `content_part_buffer.created` before appending.
    The buffer expires five minutes after creation or the last successful append.
    At most 16 buffers may be live on one connection. Live buffers and accepted
    in-flight buffered responses share a 64 MiB audio budget. Closing the connection
    discards its buffers. Each control event must fit within 512 KiB of JSON.
    """

    buffer_id: str
    """The buffer identifier, scoped to this WebSocket connection and lane."""

    content: BetaResponseContentPartBufferAudio
    """Declares the format of the audio that will be appended to a buffer.

    Encoded chunks must concatenate into a single valid file; raw chunks must
    concatenate into valid samples in the declared format.
    """

    type: Literal["content_part_buffer.create"]

    stream_id: Optional[str] = None
    """The WebSocket lane. Omit this field to use the default lane."""
