# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Iterable, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from .built_in_voice import BuiltInVoice
from .speech_eagerness import SpeechEagerness
from .custom_voice_param import CustomVoiceParam
from .initial_item_param import InitialItemParam
from .client_config_param import ClientConfigParam
from .decision_trigger_param import DecisionTriggerParam
from .client_delegation_param import ClientDelegationParam
from .decisions_delegation_config_param import DecisionsDelegationConfigParam
from .responses_delegation_config_param import ResponsesDelegationConfigParam

__all__ = [
    "MediaSessionConfigParam",
    "Audio",
    "AudioOutput",
    "AudioOutputVoice",
    "Delegation",
    "DelegationResponses",
    "DelegationDecisions",
    "WakePolicy",
]

AudioOutputVoice: TypeAlias = Union[str, BuiltInVoice, CustomVoiceParam]


class AudioOutput(TypedDict, total=False):
    """Choose the voice and output gain before starting the Live session."""

    gain_db: float
    """
    Gain applied to the mixed output before recording and encoding, from -12 to +12
    dB. Defaults to 0 dB (unchanged). Negative values lower the volume. Positive
    values raise it, subject to peak limiting. Cannot change after startup.
    """

    voice: AudioOutputVoice
    """
    The voice used for Live speech, as a built-in voice name or a custom voice
    object containing its ID. Defaults to `marin` and cannot change after startup.
    """


class Audio(TypedDict, total=False):
    """Startup audio configuration.

    WebRTC and SIP negotiate their audio format on the media transport.
    """

    output: AudioOutput
    """Choose the voice and output gain before starting the Live session."""


class DelegationResponses(TypedDict, total=False):
    """Delegate tasks to a Responses model managed by the Live session."""

    responses: Required[ResponsesDelegationConfigParam]
    """
    Backend model, prompt, and tools used when the Live session delegates a task to
    Responses.
    """

    type: Required[Literal["responses"]]
    """The delegation owner.

    Always `responses` for tasks handled by the Responses API.
    """

    acknowledgement_delay_ms: int
    """
    Milliseconds to wait before requesting an automatic spoken acknowledgement for a
    delegation. The model may still speak before this delay. Any commentary or
    thinking appended to the session cancels all pending acknowledgements, including
    those for other delegations. Defaults to 400 for Decisions sessions and 0
    (request immediately) for other sessions. Omission in a session update preserves
    the current value. Updates apply to subsequent delegations.
    """


class DelegationDecisions(TypedDict, total=False):
    decisions: Required[DecisionsDelegationConfigParam]

    type: Required[Literal["decisions"]]

    acknowledgement_delay_ms: int
    """
    Milliseconds to wait before requesting an automatic spoken acknowledgement for a
    delegation. The model may still speak before this delay. Any commentary or
    thinking appended to the session cancels all pending acknowledgements, including
    those for other delegations. Defaults to 400. Updates apply to subsequent
    delegations.
    """


Delegation: TypeAlias = Union[ClientDelegationParam, DelegationResponses, DelegationDecisions]


class WakePolicy(TypedDict, total=False):
    """Starts inference when microphone speech is detected."""

    type: Required[Literal["speech"]]
    """The wake policy type, always `speech`."""

    vad_threshold: float
    """
    The speech detection threshold for the first wake and each later wake, from 0 to
    1 inclusive. Defaults to 0.5. Higher values require stronger evidence of speech.
    This setting is independent of active turn detection.
    """


class MediaSessionConfigParam(TypedDict, total=False):
    """Startup configuration for a Live media session.

    Follow the [Live prompting guide](https://developers.openai.com/api/docs/guides/live-prompting) when writing frontend instructions and the backend prompt under delegation.responses.instructions.
    """

    model: Required[Union[str, Literal["gpt-live-1", "gpt-live-1.1", "gpt-live-1.2"]]]
    """The Live model.

    Required in the session configuration for every transport; do not pass it as a
    URL query parameter.

    Deprecated values:

    - "gpt-live-1": Announced shutdown date: 2027-06-01. See
      https://developers.openai.com/api/docs/deprecations for details and
      recommended replacements.
    """

    audio: Audio
    """Startup audio configuration.

    WebRTC and SIP negotiate their audio format on the media transport.
    """

    client: ClientConfigParam
    """
    Startup-only capabilities for an untrusted frontend attached to a unified WebRTC
    session. Trusted sideband connections are unaffected.
    """

    delegation: Optional[Delegation]
    """Who handles tasks delegated by the Live model.

    Omitted or null selects your application; use `responses` or `decisions` to
    delegate to the corresponding API.
    """

    idle_timeout_s: int
    """
    Whole seconds of inactivity after which a Live WebRTC or SIP session with a
    speech wake policy pauses inference. The connection and conversation history are
    retained. Omit to keep inference active after the first wake until the session
    ends.
    """

    input: Iterable[InitialItemParam]
    """Ordered text-only history supplied before startup.

    Supports developer, user, and assistant messages with one text part each; at
    most 128 messages and a configured rendered-token limit (8,192 by default).
    """

    instructions: Optional[str]
    """
    Frontend instructions for voice, conversation, interruptions, and when to
    delegate. Start with the
    [Live prompting guide](https://developers.openai.com/api/docs/guides/live-prompting);
    put business rules and tool workflows in a separate
    [backend prompt](https://developers.openai.com/api/docs/guides/live-delegation#start-with-your-existing-backend-prompt).
    Limited to 16,384 client-supplied tokens. Omitted or blank instructions use
    server defaults. Immutable after startup.
    """

    safety_identifier: Optional[str]
    """
    A stable identifier for your end user, used for safety monitoring and abuse
    detection.
    """

    speech_eagerness: SpeechEagerness
    """How readily the model starts speaking during a pause.

    Defaults to `medium`. With `low`, the model gives the caller more time to
    continue speaking. With `high`, the model may reply sooner or interrupt a caller
    who pauses to think. Immutable after startup.
    """

    store: bool
    """Whether to store the session for later forking and recording download.

    Defaults to false for new sessions.
    """

    triggers: Iterable[DecisionTriggerParam]
    """At most one Decisions trigger per transcript event type.

    Triggers run independently of delegation. On update, omit triggers to keep the
    current configuration, send a list to replace it, or send an empty list to
    disable triggers.
    """

    wake_policy: WakePolicy
    """Starts inference when microphone speech is detected."""
