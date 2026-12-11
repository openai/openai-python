# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Iterable, Optional
from typing_extensions import TypedDict

from ..shared_params.metadata import Metadata
from .conversation_input_item_param import ConversationInputItemParam

__all__ = ["ConversationCreateParams"]


class ConversationCreateParams(TypedDict, total=False):
    items: Optional[Iterable[ConversationInputItemParam]]
    """Initial items to include in the conversation context.

    You may add up to 20 items at a time.
    """

    metadata: Optional[Metadata]
    """Set of 16 key-value pairs that can be attached to an object.

    This can be useful for storing additional information about the object in a
    structured format.

    Keys are strings with a maximum length of 64 characters. Values are strings with
    a maximum length of 512 characters.
    """

    safety_identifier: Optional[str]
    """A stable identifier used for safety monitoring and abuse detection."""
