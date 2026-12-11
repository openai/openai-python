# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .response_input_item_param import ResponseInputItemParam
from .response_video_read_call_input_param import ResponseVideoReadCallInputParam
from .response_websocket_user_message_param import ResponseWebsocketUserMessageParam
from .response_video_metadata_call_input_param import ResponseVideoMetadataCallInputParam
from .response_video_read_call_output_input_param import ResponseVideoReadCallOutputInputParam
from .response_video_metadata_call_output_input_param import ResponseVideoMetadataCallOutputInputParam

__all__ = ["ResponseWebsocketInputItemParam"]

ResponseWebsocketInputItemParam: TypeAlias = Union[
    ResponseInputItemParam,
    ResponseWebsocketUserMessageParam,
    ResponseVideoMetadataCallInputParam,
    ResponseVideoReadCallInputParam,
    ResponseVideoMetadataCallOutputInputParam,
    ResponseVideoReadCallOutputInputParam,
]
