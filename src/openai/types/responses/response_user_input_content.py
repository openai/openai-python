# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .response_input_audio_url import ResponseInputAudioURL
from .response_input_audio_file import ResponseInputAudioFile
from .response_input_file_content import ResponseInputFileContent
from .response_input_text_content import ResponseInputTextContent
from .response_input_image_content import ResponseInputImageContent
from .response_client_video_reference import ResponseClientVideoReference
from .response_hosted_video_reference import ResponseHostedVideoReference

__all__ = ["ResponseUserInputContent"]

ResponseUserInputContent: TypeAlias = Union[
    ResponseInputTextContent,
    ResponseInputImageContent,
    ResponseInputFileContent,
    ResponseInputAudioURL,
    ResponseInputAudioFile,
    ResponseClientVideoReference,
    ResponseHostedVideoReference,
]
