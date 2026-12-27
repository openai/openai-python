# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["AgentSessionAsyncActionRequestedWebhookEvent", "Data", "DataRequestedAction"]


class DataRequestedAction(BaseModel):
    call_id: str
    """The ID of the async function call.

    Match it against the function calls in the turn items.
    """

    turn_id: str
    """The ID of the turn that issued the async function call."""

    type: Literal["function_call"]


class Data(BaseModel):
    id: str
    """The ID of the session."""

    requested_action: DataRequestedAction


class AgentSessionAsyncActionRequestedWebhookEvent(BaseModel):
    """Sent when an agent requests an asynchronous action.

    The session continues running. For a function call, use the turn and call IDs in `data.requested_action` to retrieve the function name and arguments.
    """

    id: str
    """The unique ID of the event."""

    created_at: int
    """The Unix timestamp, in seconds, when the event was created."""

    data: Data

    object: Literal["event"]
    """The object type. Always `event`."""

    type: Literal["agent.session.async_action_requested"]
    """The event type. Always `agent.session.async_action_requested`."""
