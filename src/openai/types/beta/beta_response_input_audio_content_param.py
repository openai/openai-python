# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .beta_response_input_audio_url_param import BetaResponseInputAudioURLParam
from .beta_response_input_audio_file_param import BetaResponseInputAudioFileParam

__all__ = ["BetaResponseInputAudioContentParam"]

BetaResponseInputAudioContentParam: TypeAlias = Union[BetaResponseInputAudioURLParam, BetaResponseInputAudioFileParam]
