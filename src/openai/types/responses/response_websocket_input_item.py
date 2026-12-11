# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .response_input_item import ResponseInputItem
from .response_video_read_call_input import ResponseVideoReadCallInput
from .response_websocket_user_message import ResponseWebsocketUserMessage
from .response_video_metadata_call_input import ResponseVideoMetadataCallInput
from .response_video_read_call_output_input import ResponseVideoReadCallOutputInput
from .response_video_metadata_call_output_input import ResponseVideoMetadataCallOutputInput

__all__ = ["ResponseWebsocketInputItem"]

ResponseWebsocketInputItem: TypeAlias = Union[
    ResponseInputItem,
    ResponseWebsocketUserMessage,
    ResponseVideoMetadataCallInput,
    ResponseVideoReadCallInput,
    ResponseVideoMetadataCallOutputInput,
    ResponseVideoReadCallOutputInput,
]
