# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseContentPartBufferAppendEvent"]


class BetaResponseContentPartBufferAppendEvent(BaseModel):
    """Append successive chunks of one recording in order.

    Encode each chunk
    independently as standard base64, without a data URL prefix, and wait for
    `content_part_buffer.appended` before appending again or creating a response.
    Each append is limited to 256 KiB of decoded audio and 512 KiB of control-event
    JSON. The complete clip must be at most 20 minutes and fit within the 50 MiB
    data URL limit after base64 encoding, including its prefix. Do not replay an
    append after an error or connection loss when acceptance is uncertain.
    """

    buffer_id: str
    """The buffer identifier, scoped to this WebSocket connection and lane."""

    data: str
    """Independently encoded standard base64 audio bytes, without a data URL prefix."""

    type: Literal["content_part_buffer.append"]

    stream_id: Optional[str] = None
    """The WebSocket lane. Omit this field to use the default lane."""
