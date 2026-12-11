# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union, Optional
from typing_extensions import Literal, TypeAlias

from ..._models import BaseModel
from .response_video_metadata_input import ResponseVideoMetadataInput

__all__ = ["ResponseVideoMetadataCallOutputInput", "Output"]

Output: TypeAlias = Union[ResponseVideoMetadataInput, str]


class ResponseVideoMetadataCallOutputInput(BaseModel):
    """Source video metadata or a diagnostic from a server metadata call."""

    call_id: str

    output: Output
    """Properties of the source video."""

    type: Literal["video_metadata_call_output"]

    id: Optional[str] = None

    execution: Optional[Literal["client", "server"]] = None
