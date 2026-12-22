# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional

from ..._models import BaseModel
from .realtime_audio_config_input import RealtimeAudioConfigInput
from .realtime_audio_config_output import RealtimeAudioConfigOutput

__all__ = ["RealtimeAudioConfig"]


class RealtimeAudioConfig(BaseModel):
    """Configuration for input and output audio."""

    input: Optional[RealtimeAudioConfigInput] = None
    """Leave turn detection at its default for automatic replies.

    The example uses manual turns for live transcription. Send
    `input_audio_buffer.commit` after each turn, then `response.create` to trigger a
    reply.
    """

    output: Optional[RealtimeAudioConfigOutput] = None
