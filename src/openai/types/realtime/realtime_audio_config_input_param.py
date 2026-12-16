# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import TypedDict

from .noise_reduction_type import NoiseReductionType
from .audio_transcription_param import AudioTranscriptionParam
from .realtime_audio_formats_param import RealtimeAudioFormatsParam
from .realtime_audio_input_turn_detection_param import RealtimeAudioInputTurnDetectionParam

__all__ = ["RealtimeAudioConfigInputParam", "NoiseReduction"]


class NoiseReduction(TypedDict, total=False):
    """
    When you supply a `noise_reduction` object, you must set `type` to `near_field` or `far_field`.
    Set `noise_reduction` to `null` to turn off input audio noise reduction.
    Noise reduction filters audio added to the input audio buffer before it is sent to VAD and the model.
    Filtering the audio can improve VAD and turn detection accuracy (reducing false positives) and model performance by improving perception of the input audio.
    """

    strength: float
    """Input noise suppression strength.

    Higher values apply more suppression. Defaults to 1 when noise reduction is
    first enabled. Omitting strength from a session update preserves the current
    strength.
    """

    type: NoiseReductionType
    """Type of noise reduction.

    `near_field` is for close-talking microphones such as headphones, `far_field` is
    for far-field microphones such as laptop or conference room microphones.
    """


class RealtimeAudioConfigInputParam(TypedDict, total=False):
    """
    Leave turn detection at its default for automatic voice replies.
    For manual turns, send `input_audio_buffer.commit` after each turn.
    Input transcription runs separately. Only send `response.create` to
    request a reply from the voice model in a Realtime session.
    Transcription-only sessions do not generate replies.
    """

    format: RealtimeAudioFormatsParam
    """The format of the input audio."""

    noise_reduction: Optional[NoiseReduction]
    """
    When you supply a `noise_reduction` object, you must set `type` to `near_field`
    or `far_field`. Set `noise_reduction` to `null` to turn off input audio noise
    reduction. Noise reduction filters audio added to the input audio buffer before
    it is sent to VAD and the model. Filtering the audio can improve VAD and turn
    detection accuracy (reducing false positives) and model performance by improving
    perception of the input audio.
    """

    transcription: AudioTranscriptionParam
    """Optional input transcription runs separately from the voice model.

    The transcript may differ from what the model heard. Set this field to `null` to
    turn transcription off. See
    [Realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription)
    for model and language options.
    """

    turn_detection: Optional[RealtimeAudioInputTurnDetectionParam]
    """Configuration for turn detection, either Server VAD or Semantic VAD.

    This can be set to `null` to turn off, in which case the client must manually
    trigger model response.

    Server VAD means that the model will detect the start and end of speech based on
    audio volume and respond at the end of user speech.

    Semantic VAD is more advanced and uses a turn detection model (in conjunction
    with VAD) to semantically estimate whether the user has finished speaking, then
    dynamically sets a timeout based on this probability. For example, if user audio
    trails off with "uhhm", the model will score a low probability of turn end and
    wait longer for the user to continue speaking. This can be useful for more
    natural conversations, but may have a higher latency.

    For `gpt-live-transcribe` or `gpt-realtime-whisper` transcription sessions, turn
    detection must be set to `null`. These models do not support VAD.
    """
