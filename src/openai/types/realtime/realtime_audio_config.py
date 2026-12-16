# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional

from ..._models import BaseModel
from .realtime_audio_config_input import RealtimeAudioConfigInput
from .realtime_audio_config_output import RealtimeAudioConfigOutput

__all__ = ["RealtimeAudioConfig"]


class RealtimeAudioConfig(BaseModel):
    """Configuration for input and output audio."""

    input: Optional[RealtimeAudioConfigInput] = None
    """
    Leave turn detection at its default for automatic voice replies. For manual
    turns, send `input_audio_buffer.commit` after each turn. Input transcription
    runs separately. Only send `response.create` to request a reply from the voice
    model in a Realtime session. Transcription-only sessions do not generate
    replies.
    """

    output: Optional[RealtimeAudioConfigOutput] = None
