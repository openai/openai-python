# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .beta_response_input_audio_url import BetaResponseInputAudioURL
from .beta_response_input_audio_file import BetaResponseInputAudioFile
from .beta_response_input_file_content import BetaResponseInputFileContent
from .beta_response_input_text_content import BetaResponseInputTextContent
from .beta_response_input_image_content import BetaResponseInputImageContent
from .beta_response_client_video_reference import BetaResponseClientVideoReference
from .beta_response_hosted_video_reference import BetaResponseHostedVideoReference

__all__ = ["BetaResponseUserInputContent"]

BetaResponseUserInputContent: TypeAlias = Union[
    BetaResponseInputTextContent,
    BetaResponseInputImageContent,
    BetaResponseInputFileContent,
    BetaResponseInputAudioURL,
    BetaResponseInputAudioFile,
    BetaResponseClientVideoReference,
    BetaResponseHostedVideoReference,
]
