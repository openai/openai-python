# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from ..._utils import PropertyInfo
from ..._models import BaseModel
from .response_input_audio_url import ResponseInputAudioURL
from .response_input_audio_file import ResponseInputAudioFile
from .response_input_file_content import ResponseInputFileContent
from .response_input_text_content import ResponseInputTextContent
from .response_input_image_content import ResponseInputImageContent
from .response_client_video_reference import ResponseClientVideoReference
from .response_hosted_video_reference import ResponseHostedVideoReference
from .response_content_part_buffer_reference import ResponseContentPartBufferReference

__all__ = ["ResponseWebsocketUserMessage", "ContentContentPart"]

ContentContentPart: TypeAlias = Annotated[
    Union[
        ResponseInputTextContent,
        ResponseInputImageContent,
        ResponseInputFileContent,
        ResponseInputAudioURL,
        ResponseInputAudioFile,
        ResponseClientVideoReference,
        ResponseHostedVideoReference,
        ResponseContentPartBufferReference,
    ],
    PropertyInfo(discriminator="type"),
]


class ResponseWebsocketUserMessage(BaseModel):
    """
    A user message with text, images, files, audio, video references, or temporary content buffers. Buffer references
    are only accepted over WebSocket, in the content of a user message.
    """

    content: Union[str, List[ContentContentPart]]

    role: Literal["user"]

    status: Optional[Literal["in_progress", "completed", "incomplete"]] = None
    """The status of the item, populated when items are returned via API."""

    type: Optional[Literal["message"]] = None
