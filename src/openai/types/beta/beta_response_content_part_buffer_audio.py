# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel
from .beta_response_input_audio_format import BetaResponseInputAudioFormat

__all__ = ["BetaResponseContentPartBufferAudio"]


class BetaResponseContentPartBufferAudio(BaseModel):
    """Declares the format of the audio that will be appended to a buffer.

    Encoded
    chunks must concatenate into a single valid file; raw chunks must concatenate
    into valid samples in the declared format.
    """

    format: BetaResponseInputAudioFormat
    """Audio format.

    For WAV, MP3, M4A, WebM, and Ogg, omit `sample_rate`. For raw PCM, use
    `audio/pcm` with an integer `sample_rate` from 8,000 to 48,000 Hz. Raw PCM must
    be mono, signed 16-bit little-endian.
    """

    type: Literal["input_audio"]
