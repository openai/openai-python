# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import Literal, Annotated, TypeAlias

from ..._utils import PropertyInfo
from ..._models import BaseModel

__all__ = ["ResponseInputAudioFormat", "EncodedAudioFormatParam", "RawAudioFormatParam"]


class EncodedAudioFormatParam(BaseModel):
    """A WAV, MP3, M4A, WebM, or Ogg container.

    Omit `sample_rate`; the container carries its audio metadata.
    """

    type: Literal["audio/wav", "audio/mpeg", "audio/mp4", "audio/webm", "audio/ogg"]


class RawAudioFormatParam(BaseModel):
    """Headerless mono, signed 16-bit little-endian PCM.

    Declare the actual source sample rate.
    """

    sample_rate: int
    """Source sample rate in Hz, as an integer from 8,000 through 48,000."""

    type: Literal["audio/pcm"]


ResponseInputAudioFormat: TypeAlias = Annotated[
    Union[EncodedAudioFormatParam, RawAudioFormatParam], PropertyInfo(discriminator="type")
]
