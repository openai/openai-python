# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Optional
from typing_extensions import Literal

from ..._models import BaseModel
from .response_user_input_content import ResponseUserInputContent

__all__ = ["ResponseMediaUserMessage"]


class ResponseMediaUserMessage(BaseModel):
    """
    A user message containing text, images, files, audio, or video references.
    Each `input_audio` part requires exactly one source, either a base64 data
    URL in `audio_url` or an uploaded file ID in `file_id`.
    """

    content: List[ResponseUserInputContent]

    role: Literal["user"]

    type: Optional[Literal["message"]] = None
