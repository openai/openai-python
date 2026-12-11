# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseContentPartBufferDeleteEventParam"]


class BetaResponseContentPartBufferDeleteEventParam(TypedDict, total=False):
    """Discard a live, unused audio buffer on this connection and lane."""

    buffer_id: Required[str]
    """The buffer identifier, scoped to this WebSocket connection and lane."""

    type: Required[Literal["content_part_buffer.delete"]]

    stream_id: str
    """The WebSocket lane. Omit this field to use the default lane."""
