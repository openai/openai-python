# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .response_input_audio_url_param import ResponseInputAudioURLParam
from .response_input_audio_file_param import ResponseInputAudioFileParam
from .response_input_file_content_param import ResponseInputFileContentParam
from .response_input_text_content_param import ResponseInputTextContentParam
from .response_input_image_content_param import ResponseInputImageContentParam
from .response_client_video_reference_param import ResponseClientVideoReferenceParam
from .response_hosted_video_reference_param import ResponseHostedVideoReferenceParam

__all__ = ["ResponseUserInputContentParam"]

ResponseUserInputContentParam: TypeAlias = Union[
    ResponseInputTextContentParam,
    ResponseInputImageContentParam,
    ResponseInputFileContentParam,
    ResponseInputAudioURLParam,
    ResponseInputAudioFileParam,
    ResponseClientVideoReferenceParam,
    ResponseHostedVideoReferenceParam,
]
