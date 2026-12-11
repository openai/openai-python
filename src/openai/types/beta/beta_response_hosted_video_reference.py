# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaResponseHostedVideoReference"]


class BetaResponseHostedVideoReference(BaseModel):
    """An uploaded video the server reads through the Files API."""

    execution: Literal["server"]

    file_id: str
    """The ID of the uploaded video file, 1 to 64 UTF-8 bytes."""

    type: Literal["input_video_reference"]
