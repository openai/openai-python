# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseContentPartBufferReference"]


class BetaResponseContentPartBufferReference(BaseModel):
    """
    A reference to one temporary content buffer on this WebSocket connection and
    lane. Only valid inside user-message content in `response.create`. Acceptance
    consumes the buffer once. A connection accepts at most 16 in-flight buffered
    responses. The reference contains exactly `type` and `buffer_id`; it is not a
    stored item or output content.
    """

    buffer_id: str
    """The identifier supplied when creating the buffer."""

    type: Literal["content_part_buffer_reference"]
