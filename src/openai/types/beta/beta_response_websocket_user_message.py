# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from ..._utils import PropertyInfo
from ..._models import BaseModel
from .beta_response_input_audio_url import BetaResponseInputAudioURL
from .beta_response_input_audio_file import BetaResponseInputAudioFile
from .beta_response_input_file_content import BetaResponseInputFileContent
from .beta_response_input_text_content import BetaResponseInputTextContent
from .beta_response_input_image_content import BetaResponseInputImageContent
from .beta_response_client_video_reference import BetaResponseClientVideoReference
from .beta_response_hosted_video_reference import BetaResponseHostedVideoReference
from .beta_response_content_part_buffer_reference import BetaResponseContentPartBufferReference

__all__ = ["BetaResponseWebsocketUserMessage", "ContentContentPart", "Agent"]

ContentContentPart: TypeAlias = Annotated[
    Union[
        BetaResponseInputTextContent,
        BetaResponseInputImageContent,
        BetaResponseInputFileContent,
        BetaResponseInputAudioURL,
        BetaResponseInputAudioFile,
        BetaResponseClientVideoReference,
        BetaResponseHostedVideoReference,
        BetaResponseContentPartBufferReference,
    ],
    PropertyInfo(discriminator="type"),
]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class BetaResponseWebsocketUserMessage(BaseModel):
    """
    A user message with text, images, files, audio, video references, or temporary content buffers. Buffer references
    are only accepted over WebSocket, in the content of a user message.
    """

    content: Union[str, List[ContentContentPart]]

    role: Literal["user"]

    agent: Optional[Agent] = None
    """The agent that produced this item."""

    status: Optional[Literal["in_progress", "completed", "incomplete"]] = None
    """The status of the item, populated when items are returned via API."""

    type: Optional[Literal["message"]] = None
