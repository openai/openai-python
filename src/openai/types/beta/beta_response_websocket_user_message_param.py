# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Iterable, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from .beta_response_input_audio_url_param import BetaResponseInputAudioURLParam
from .beta_response_input_audio_file_param import BetaResponseInputAudioFileParam
from .beta_response_input_file_content_param import BetaResponseInputFileContentParam
from .beta_response_input_text_content_param import BetaResponseInputTextContentParam
from .beta_response_input_image_content_param import BetaResponseInputImageContentParam
from .beta_response_client_video_reference_param import BetaResponseClientVideoReferenceParam
from .beta_response_hosted_video_reference_param import BetaResponseHostedVideoReferenceParam
from .beta_response_content_part_buffer_reference_param import BetaResponseContentPartBufferReferenceParam

__all__ = ["BetaResponseWebsocketUserMessageParam", "ContentContentPart", "Agent"]

ContentContentPart: TypeAlias = Union[
    BetaResponseInputTextContentParam,
    BetaResponseInputImageContentParam,
    BetaResponseInputFileContentParam,
    BetaResponseInputAudioURLParam,
    BetaResponseInputAudioFileParam,
    BetaResponseClientVideoReferenceParam,
    BetaResponseHostedVideoReferenceParam,
    BetaResponseContentPartBufferReferenceParam,
]


class Agent(TypedDict, total=False):
    """The agent that produced this item."""

    agent_name: Required[str]
    """The canonical name of the agent that produced this item."""


class BetaResponseWebsocketUserMessageParam(TypedDict, total=False):
    """
    A user message with text, images, files, audio, video references, or temporary content buffers. Buffer references
    are only accepted over WebSocket, in the content of a user message.
    """

    content: Required[Union[str, Iterable[ContentContentPart]]]

    role: Required[Literal["user"]]

    agent: Optional[Agent]
    """The agent that produced this item."""

    status: Literal["in_progress", "completed", "incomplete"]
    """The status of the item, populated when items are returned via API."""

    type: Literal["message"]
