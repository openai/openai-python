# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .response_input_audio_url import ResponseInputAudioURL
from .response_input_audio_file import ResponseInputAudioFile

__all__ = ["ResponseInputAudioContent"]

ResponseInputAudioContent: TypeAlias = Union[ResponseInputAudioURL, ResponseInputAudioFile]
