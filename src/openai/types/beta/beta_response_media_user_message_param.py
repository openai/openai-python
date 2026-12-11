# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Iterable
from typing_extensions import Literal, Required, TypedDict

from .beta_response_user_input_content_param import BetaResponseUserInputContentParam

__all__ = ["BetaResponseMediaUserMessageParam"]


class BetaResponseMediaUserMessageParam(TypedDict, total=False):
    """
    A user message containing text, images, files, audio, or video references.
    Each `input_audio` part requires exactly one source, either a base64 data
    URL in `audio_url` or an uploaded file ID in `file_id`.
    """

    content: Required[Iterable[BetaResponseUserInputContentParam]]

    role: Required[Literal["user"]]

    type: Literal["message"]
