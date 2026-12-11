# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from .response_video_media_input_param import ResponseVideoMediaInputParam

__all__ = ["ResponseVideoReadCallOutputInputParam", "Output"]

Output: TypeAlias = Union[ResponseVideoMediaInputParam, str]


class ResponseVideoReadCallOutputInputParam(TypedDict, total=False):
    """Media or a diagnostic supplied in response to a video read call."""

    call_id: Required[str]

    execution: Required[Literal["client", "server"]]

    output: Required[Output]
    """Return a diagnostic string if the requested media could not be read."""

    status: Required[Literal["completed"]]
    """The tool finished processing the call and returned media or a diagnostic."""

    type: Required[Literal["video_read_call_output"]]

    id: Optional[str]
