# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import Literal, TypeAlias

from ..._models import BaseModel
from .response_video_metadata import ResponseVideoMetadata

__all__ = ["ResponseVideoMetadataCallOutput", "Output"]

Output: TypeAlias = Union[ResponseVideoMetadata, str]


class ResponseVideoMetadataCallOutput(BaseModel):
    """Metadata returned in response to a video call."""

    id: str

    call_id: str

    execution: Literal["client", "server"]

    output: Output
    """Properties of the source video."""

    type: Literal["video_metadata_call_output"]
