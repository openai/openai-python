# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from .response_video_metadata_input_param import ResponseVideoMetadataInputParam

__all__ = ["ResponseVideoMetadataCallOutputInputParam", "Output"]

Output: TypeAlias = Union[ResponseVideoMetadataInputParam, str]


class ResponseVideoMetadataCallOutputInputParam(TypedDict, total=False):
    """Source video metadata or a diagnostic from a server metadata call."""

    call_id: Required[str]

    output: Required[Output]
    """Properties of the source video."""

    type: Required[Literal["video_metadata_call_output"]]

    id: Optional[str]

    execution: Literal["client", "server"]
