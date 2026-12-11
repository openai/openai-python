# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .beta_response_input_item_param import BetaResponseInputItemParam
from .beta_response_video_read_call_input_param import BetaResponseVideoReadCallInputParam
from .beta_response_websocket_user_message_param import BetaResponseWebsocketUserMessageParam
from .beta_response_video_metadata_call_input_param import BetaResponseVideoMetadataCallInputParam
from .beta_response_video_read_call_output_input_param import BetaResponseVideoReadCallOutputInputParam
from .beta_response_video_metadata_call_output_input_param import BetaResponseVideoMetadataCallOutputInputParam

__all__ = ["BetaResponseWebsocketInputItemParam"]

BetaResponseWebsocketInputItemParam: TypeAlias = Union[
    BetaResponseInputItemParam,
    BetaResponseWebsocketUserMessageParam,
    BetaResponseVideoMetadataCallInputParam,
    BetaResponseVideoReadCallInputParam,
    BetaResponseVideoMetadataCallOutputInputParam,
    BetaResponseVideoReadCallOutputInputParam,
]
