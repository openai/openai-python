# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import Annotated, TypeAlias

from ..._utils import PropertyInfo
from .response_input_file import ResponseInputFile
from .response_input_text import ResponseInputText
from .response_input_image import ResponseInputImage
from .response_returned_input_audio import ResponseReturnedInputAudio
from .response_returned_video_reference import ResponseReturnedVideoReference

__all__ = ["ResponseReturnedInputContent"]

ResponseReturnedInputContent: TypeAlias = Annotated[
    Union[
        ResponseInputText,
        ResponseInputImage,
        ResponseInputFile,
        ResponseReturnedInputAudio,
        ResponseReturnedVideoReference,
    ],
    PropertyInfo(discriminator="type"),
]
