# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseContentPartBufferAppendedEvent"]


class BetaResponseContentPartBufferAppendedEvent(BaseModel):
    """Acknowledges an append and reports the refreshed expiration time."""

    buffer_id: str
    """The buffer identifier, scoped to this WebSocket connection and lane."""

    expires_at: int
    """Unix timestamp in seconds when this unused buffer expires."""

    type: Literal["content_part_buffer.appended"]

    stream_id: Optional[str] = None
    """The WebSocket lane. Omit this field to use the default lane."""
