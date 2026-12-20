# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional
from typing_extensions import Literal

from ..._models import BaseModel
from .beta_response_usage import BetaResponseUsage
from .beta_response_output_item import BetaResponseOutputItem

__all__ = ["BetaCompactedResponse", "Image"]


class Image(BaseModel):
    context_compression: Literal["enabled", "disabled"]
    """Effective image context optimization policy."""


class BetaCompactedResponse(BaseModel):
    id: str
    """The unique identifier for the compacted response."""

    created_at: int
    """Unix timestamp (in seconds) when the compacted conversation was created."""

    object: Literal["response.compaction"]
    """The object type. Always `response.compaction`."""

    output: List[BetaResponseOutputItem]
    """
    The compacted history can include retained messages, tool calls, other output
    items, and compaction records. To continue the conversation, pass the entire
    array as input in its original order.
    """

    usage: BetaResponseUsage
    """
    Token accounting for the compaction pass, including cached, reasoning, and total
    tokens.
    """

    image: Optional[Image] = None

    safety_identifier: Optional[str] = None
    """A stable identifier that was used for safety monitoring and abuse detection."""

    service_tier: Optional[str] = None
    """The service tier used for compaction, when reported."""
