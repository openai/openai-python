# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from ..._utils import PropertyInfo
from ..._models import BaseModel
from .audio_format import AudioFormat
from .custom_voice import CustomVoice
from .initial_item import InitialItem
from .client_config import ClientConfig
from .built_in_voice import BuiltInVoice
from .decision_trigger import DecisionTrigger
from .speech_eagerness import SpeechEagerness
from .client_delegation import ClientDelegation
from .decisions_delegation_config import DecisionsDelegationConfig
from .responses_delegation_config import ResponsesDelegationConfig

__all__ = [
    "SessionResource",
    "Audio",
    "AudioOutput",
    "AudioOutputVoice",
    "Delegation",
    "DelegationResponses",
    "DelegationDecisions",
]

AudioOutputVoice: TypeAlias = Union[str, BuiltInVoice, CustomVoice]


class AudioOutput(BaseModel):
    """Voice and gain settings for Live audio output."""

    gain_db: Optional[float] = None
    """
    Gain applied to the mixed output before recording and encoding, from -12 to +12
    dB. Defaults to 0 dB (unchanged). Negative values lower the volume. Positive
    values raise it, subject to peak limiting. Cannot change after startup.
    """

    voice: Optional[AudioOutputVoice] = None
    """
    The voice used for Live speech, as a built-in voice name or a custom voice
    object containing its ID. Defaults to `marin` and cannot change after startup.
    """


class Audio(BaseModel):
    """Startup audio configuration.

    Only primary WebSockets accept audio.format; WebRTC and SIP negotiate their media format. Voice and format are immutable after startup.
    """

    format: Optional[AudioFormat] = None
    """
    Audio encoding and sample rate for audio sent and received over a Live WebSocket
    connection. WebRTC and SIP negotiate their media format separately.
    """

    output: Optional[AudioOutput] = None
    """Voice and gain settings for Live audio output."""


class DelegationResponses(BaseModel):
    """Delegate tasks to a Responses model managed by the Live session."""

    responses: ResponsesDelegationConfig
    """
    Backend model, prompt, and tools used when the Live session delegates a task to
    Responses.
    """

    type: Literal["responses"]
    """The delegation owner.

    Always `responses` for tasks handled by the Responses API.
    """

    acknowledgement_delay_ms: Optional[int] = None
    """
    Milliseconds to wait before requesting an automatic spoken acknowledgement for a
    delegation. The model may still speak before this delay. Any commentary or
    thinking appended to the session cancels all pending acknowledgements, including
    those for other delegations. Defaults to 400 for Decisions sessions and 0
    (request immediately) for other sessions. Omission in a session update preserves
    the current value. Updates apply to subsequent delegations.
    """


class DelegationDecisions(BaseModel):
    decisions: DecisionsDelegationConfig

    type: Literal["decisions"]

    acknowledgement_delay_ms: Optional[int] = None
    """
    Milliseconds to wait before requesting an automatic spoken acknowledgement for a
    delegation. The model may still speak before this delay. Any commentary or
    thinking appended to the session cancels all pending acknowledgements, including
    those for other delegations. Defaults to 400. Updates apply to subsequent
    delegations.
    """


Delegation: TypeAlias = Annotated[
    Union[ClientDelegation, DelegationResponses, DelegationDecisions, None], PropertyInfo(discriminator="type")
]


class SessionResource(BaseModel):
    """The resolved Live session configuration and server-assigned session metadata."""

    id: str
    """The unique ID of the Live session.

    Use this ID for sideband connections, forking, and recording download.
    """

    expires_at: int
    """The Unix timestamp, in seconds, at which the Live session expires."""

    model: Union[str, Literal["gpt-live-1", "gpt-live-1.1", "gpt-live-1.2"]]
    """The Live model.

    Required in the session configuration for every transport; do not pass it as a
    URL query parameter.

    Deprecated values:

    - "gpt-live-1": Announced shutdown date: 2027-06-01. See
      https://developers.openai.com/api/docs/deprecations for details and
      recommended replacements.
    """

    status: Literal["active"]
    """The status of the session snapshot.

    Always `active`, including the final snapshot in session.closed; use the event
    type to determine that the session has closed.
    """

    audio: Optional[Audio] = None
    """Startup audio configuration.

    Only primary WebSockets accept audio.format; WebRTC and SIP negotiate their
    media format. Voice and format are immutable after startup.
    """

    client: Optional[ClientConfig] = None
    """
    Startup-only capabilities for an untrusted frontend attached to a unified WebRTC
    session. Trusted sideband connections are unaffected.
    """

    delegation: Optional[Delegation] = None
    """Who handles tasks delegated by the Live model.

    Omitted or null selects your application; use `responses` or `decisions` to
    delegate to the corresponding API.
    """

    input: Optional[List[InitialItem]] = None
    """Ordered text-only history supplied before startup.

    Supports developer, user, and assistant messages with one text part each; at
    most 128 messages and a configured rendered-token limit (8,192 by default).
    """

    instructions: Optional[str] = None
    """
    Frontend instructions for voice, conversation, interruptions, and when to
    delegate. Start with the
    [Live prompting guide](https://developers.openai.com/api/docs/guides/live-prompting);
    put business rules and tool workflows in a separate
    [backend prompt](https://developers.openai.com/api/docs/guides/live-delegation#start-with-your-existing-backend-prompt).
    Limited to 16,384 client-supplied tokens. Omitted or blank instructions use
    server defaults. Immutable after startup.
    """

    safety_identifier: Optional[str] = None
    """
    A stable identifier for your end user, used for safety monitoring and abuse
    detection.
    """

    speech_eagerness: Optional[SpeechEagerness] = None
    """The speech eagerness resolved at session startup.

    Older snapshots may omit this field.
    """

    store: Optional[bool] = None
    """Whether to store the session for later forking and recording download.

    Defaults to false for new sessions.
    """

    triggers: Optional[List[DecisionTrigger]] = None
    """At most one Decisions trigger per transcript event type.

    Triggers run independently of delegation. On update, omit triggers to keep the
    current configuration, send a list to replace it, or send an empty list to
    disable triggers.
    """
