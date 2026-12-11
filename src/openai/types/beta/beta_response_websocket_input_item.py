# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .beta_response_input_item import BetaResponseInputItem
from .beta_response_video_read_call_input import BetaResponseVideoReadCallInput
from .beta_response_websocket_user_message import BetaResponseWebsocketUserMessage
from .beta_response_video_metadata_call_input import BetaResponseVideoMetadataCallInput
from .beta_response_video_read_call_output_input import BetaResponseVideoReadCallOutputInput
from .beta_response_video_metadata_call_output_input import BetaResponseVideoMetadataCallOutputInput

__all__ = ["BetaResponseWebsocketInputItem"]

BetaResponseWebsocketInputItem: TypeAlias = Union[
    BetaResponseInputItem,
    BetaResponseWebsocketUserMessage,
    BetaResponseVideoMetadataCallInput,
    BetaResponseVideoReadCallInput,
    BetaResponseVideoMetadataCallOutputInput,
    BetaResponseVideoReadCallOutputInput,
]
