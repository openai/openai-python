# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseClientVideoReference"]


class BetaResponseClientVideoReference(BaseModel):
    """A video the client reads locally."""

    execution: Literal["client"]

    type: Literal["input_video_reference"]

    video_id: str
    """The client video ID, 1 to 64 UTF-8 bytes."""
