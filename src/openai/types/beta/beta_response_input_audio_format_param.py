# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import Literal, Required, TypeAlias, TypedDict

__all__ = ["BetaResponseInputAudioFormatParam", "BetaEncodedAudioFormatParam", "BetaRawAudioFormatParam"]


class BetaEncodedAudioFormatParam(TypedDict, total=False):
    """A WAV, MP3, M4A, WebM, or Ogg container.

    Omit `sample_rate`; the container carries its audio metadata.
    """

    type: Required[Literal["audio/wav", "audio/mpeg", "audio/mp4", "audio/webm", "audio/ogg"]]


class BetaRawAudioFormatParam(TypedDict, total=False):
    """Headerless mono, signed 16-bit little-endian PCM.

    Declare the actual source sample rate.
    """

    sample_rate: Required[int]
    """Source sample rate in Hz, as an integer from 8,000 through 48,000."""

    type: Required[Literal["audio/pcm"]]


BetaResponseInputAudioFormatParam: TypeAlias = Union[BetaEncodedAudioFormatParam, BetaRawAudioFormatParam]
