# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .response_input_audio_url_param import ResponseInputAudioURLParam
from .response_input_audio_file_param import ResponseInputAudioFileParam

__all__ = ["ResponseInputAudioContentParam"]

ResponseInputAudioContentParam: TypeAlias = Union[ResponseInputAudioURLParam, ResponseInputAudioFileParam]
