# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import TypedDict

from .realtime_audio_config_input_param import RealtimeAudioConfigInputParam
from .realtime_audio_config_output_param import RealtimeAudioConfigOutputParam

__all__ = ["RealtimeAudioConfigParam"]


class RealtimeAudioConfigParam(TypedDict, total=False):
    """Configuration for input and output audio."""

    input: RealtimeAudioConfigInputParam
    """
    Leave turn detection at its default for automatic voice replies. For manual
    turns, send `input_audio_buffer.commit` after each turn. Input transcription
    runs separately. Only send `response.create` to request a reply from the voice
    model in a Realtime session. Transcription-only sessions do not generate
    replies.
    """

    output: RealtimeAudioConfigOutputParam
