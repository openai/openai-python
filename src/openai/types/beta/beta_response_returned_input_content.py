# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import Annotated, TypeAlias

from ..._utils import PropertyInfo
from .beta_response_input_file import BetaResponseInputFile
from .beta_response_input_text import BetaResponseInputText
from .beta_response_input_image import BetaResponseInputImage
from .beta_response_returned_input_audio import BetaResponseReturnedInputAudio
from .beta_response_returned_video_reference import BetaResponseReturnedVideoReference

__all__ = ["BetaResponseReturnedInputContent"]

BetaResponseReturnedInputContent: TypeAlias = Annotated[
    Union[
        BetaResponseInputText,
        BetaResponseInputImage,
        BetaResponseInputFile,
        BetaResponseReturnedInputAudio,
        BetaResponseReturnedVideoReference,
    ],
    PropertyInfo(discriminator="type"),
]
