# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseContentPartBufferDeleteEvent"]


class BetaResponseContentPartBufferDeleteEvent(BaseModel):
    """Discard a live, unused audio buffer on this connection and lane."""

    buffer_id: str
    """The buffer identifier, scoped to this WebSocket connection and lane."""

    type: Literal["content_part_buffer.delete"]

    stream_id: Optional[str] = None
    """The WebSocket lane. Omit this field to use the default lane."""
