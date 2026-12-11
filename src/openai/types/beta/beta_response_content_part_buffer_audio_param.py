# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

from .beta_response_input_audio_format_param import BetaResponseInputAudioFormatParam

__all__ = ["BetaResponseContentPartBufferAudioParam"]


class BetaResponseContentPartBufferAudioParam(TypedDict, total=False):
    """Declares the format of the audio that will be appended to a buffer.

    Encoded
    chunks must concatenate into a single valid file; raw chunks must concatenate
    into valid samples in the declared format.
    """

    format: Required[BetaResponseInputAudioFormatParam]
    """Audio format.

    For WAV, MP3, M4A, WebM, and Ogg, omit `sample_rate`. For raw PCM, use
    `audio/pcm` with an integer `sample_rate` from 8,000 to 48,000 Hz. Raw PCM must
    be mono, signed 16-bit little-endian.
    """

    type: Required[Literal["input_audio"]]
