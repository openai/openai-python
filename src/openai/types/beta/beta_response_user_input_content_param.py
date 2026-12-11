# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .beta_response_input_audio_url_param import BetaResponseInputAudioURLParam
from .beta_response_input_audio_file_param import BetaResponseInputAudioFileParam
from .beta_response_input_file_content_param import BetaResponseInputFileContentParam
from .beta_response_input_text_content_param import BetaResponseInputTextContentParam
from .beta_response_input_image_content_param import BetaResponseInputImageContentParam
from .beta_response_client_video_reference_param import BetaResponseClientVideoReferenceParam
from .beta_response_hosted_video_reference_param import BetaResponseHostedVideoReferenceParam

__all__ = ["BetaResponseUserInputContentParam"]

BetaResponseUserInputContentParam: TypeAlias = Union[
    BetaResponseInputTextContentParam,
    BetaResponseInputImageContentParam,
    BetaResponseInputFileContentParam,
    BetaResponseInputAudioURLParam,
    BetaResponseInputAudioFileParam,
    BetaResponseClientVideoReferenceParam,
    BetaResponseHostedVideoReferenceParam,
]
