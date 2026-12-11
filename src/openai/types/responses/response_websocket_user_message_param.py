# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Iterable
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from .response_input_audio_url_param import ResponseInputAudioURLParam
from .response_input_audio_file_param import ResponseInputAudioFileParam
from .response_input_file_content_param import ResponseInputFileContentParam
from .response_input_text_content_param import ResponseInputTextContentParam
from .response_input_image_content_param import ResponseInputImageContentParam
from .response_client_video_reference_param import ResponseClientVideoReferenceParam
from .response_hosted_video_reference_param import ResponseHostedVideoReferenceParam
from .response_content_part_buffer_reference_param import ResponseContentPartBufferReferenceParam

__all__ = ["ResponseWebsocketUserMessageParam", "ContentContentPart"]

ContentContentPart: TypeAlias = Union[
    ResponseInputTextContentParam,
    ResponseInputImageContentParam,
    ResponseInputFileContentParam,
    ResponseInputAudioURLParam,
    ResponseInputAudioFileParam,
    ResponseClientVideoReferenceParam,
    ResponseHostedVideoReferenceParam,
    ResponseContentPartBufferReferenceParam,
]


class ResponseWebsocketUserMessageParam(TypedDict, total=False):
    """
    A user message with text, images, files, audio, video references, or temporary content buffers. Buffer references
    are only accepted over WebSocket, in the content of a user message.
    """

    content: Required[Union[str, Iterable[ContentContentPart]]]

    role: Required[Literal["user"]]

    status: Literal["in_progress", "completed", "incomplete"]
    """The status of the item, populated when items are returned via API."""

    type: Literal["message"]
