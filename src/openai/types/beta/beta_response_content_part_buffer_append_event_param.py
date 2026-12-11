# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import Literal, Required, Annotated, TypedDict

from ..._types import Base64FileInput
from ..._utils import PropertyInfo
from ..._models import set_pydantic_config

__all__ = ["BetaResponseContentPartBufferAppendEventParam"]


class BetaResponseContentPartBufferAppendEventParam(TypedDict, total=False):
    """Append successive chunks of one recording in order.

    Encode each chunk
    independently as standard base64, without a data URL prefix, and wait for
    `content_part_buffer.appended` before appending again or creating a response.
    Each append is limited to 256 KiB of decoded audio and 512 KiB of control-event
    JSON. The complete clip must be at most 20 minutes and fit within the 50 MiB
    data URL limit after base64 encoding, including its prefix. Do not replay an
    append after an error or connection loss when acceptance is uncertain.
    """

    buffer_id: Required[str]
    """The buffer identifier, scoped to this WebSocket connection and lane."""

    data: Required[Annotated[Union[str, Base64FileInput], PropertyInfo(format="base64")]]
    """Independently encoded standard base64 audio bytes, without a data URL prefix."""

    type: Required[Literal["content_part_buffer.append"]]

    stream_id: str
    """The WebSocket lane. Omit this field to use the default lane."""


set_pydantic_config(BetaResponseContentPartBufferAppendEventParam, {"arbitrary_types_allowed": True})
