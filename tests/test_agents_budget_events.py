from __future__ import annotations

from typing import Iterator
from typing_extensions import override

import pytest

from openai import OpenAI, AsyncOpenAI
from openai.types.beta import AgentSessionErrorEvent
from openai.lib.beta.agents import AgentTurnResultError
from tests.lib.streaming.agents.test_results import ResultServer, collect, message, creation as creation
from tests.lib.streaming.agents.test_streams import EventBody, sdk as sdk, session, turn_event

EVENT_VERSION_HEADER = "OpenAI-Agents-Event-Version"


@pytest.fixture
def server() -> ResultServer:
    return ResultServer()


@pytest.fixture(autouse=True)
def private_wire_events(sdk: OpenAI | AsyncOpenAI) -> None:
    # Match default client behavior for private frames outside the public union.
    sdk._strict_response_validation = False


def budget(session_id: str = "session_test") -> dict[str, object]:
    resource = session("budget_reached")
    resource["id"] = session_id
    return {"type": "agent.session.budget_reached", "session": resource}


def budget_warning(*, threshold_percentage: int, event_id: str) -> dict[str, object]:
    return {
        "type": "agent.session.budget_consumed_percentage",
        "event_id": event_id,
        "session_id": "session_test",
        "threshold_percentage": threshold_percentage,
        "spend_control": {"currency": "usd", "limit": 12_345},
    }


class NamedEventBody(EventBody):
    @override
    def __iter__(self) -> Iterator[bytes]:
        for chunk, event in zip(super().__iter__(), self.events, strict=True):
            yield f"event: {event['type']}\n".encode() + chunk


async def test_budget_warning_is_nonterminal_and_event_id_is_stable(
    sdk: OpenAI | AsyncOpenAI, server: ResultServer, creation: bool
) -> None:
    sdk._strict_response_validation = True
    lower_warning = budget_warning(threshold_percentage=83, event_id="event_budget_83")
    higher_warning = budget_warning(threshold_percentage=90, event_id="event_budget_90")
    server.body = EventBody(
        [
            turn_event("created"),
            lower_warning,
            message(),
            turn_event("completed"),
            higher_warning,
            higher_warning,
            budget(),
        ]
    )
    if isinstance(sdk, AsyncOpenAI):
        stream = (
            await sdk.beta.agents.sessions.create(
                agent={"model": "test-model"}, environment={"type": "none"}, input="Question", stream=True
            )
            if creation
            else sdk.beta.agents.sessions.stream("session_test", input="Question")
        )
        async with stream:
            stream.with_result_collection()
            events = [event async for event in stream]
            result = await stream.get_final_result()
    else:
        stream = (
            sdk.beta.agents.sessions.create(
                agent={"model": "test-model"}, environment={"type": "none"}, input="Question", stream=True
            )
            if creation
            else sdk.beta.agents.sessions.stream("session_test", input="Question")
        )
        with stream:
            stream.with_result_collection()
            events = list(stream)
            result = stream.get_final_result()

    warning_events = [event for event in events if event.type == "agent.session.budget_consumed_percentage"]
    assert [event.threshold_percentage for event in warning_events] == ([83, 90, 90] if creation else [83, 90])
    assert [event.event_id for event in warning_events] == (
        ["event_budget_83", "event_budget_90", "event_budget_90"]
        if creation
        else ["event_budget_83", "event_budget_90"]
    )
    assert all(event.session_id == "session_test" for event in warning_events)
    assert [(event.spend_control.currency, event.spend_control.limit) for event in warning_events] == [
        ("usd", 12_345)
    ] * len(warning_events)
    assert [event.to_dict() for event in warning_events] == (
        [lower_warning, higher_warning, higher_warning] if creation else [lower_warning, higher_warning]
    )
    assert events[-1].type == "agent.session.budget_reached"
    assert result.turn.status == "completed"
    assert result.output_text == "answer"
    assert server.body.read_count == 7
    assert server.body.closed
    assert all(request.headers["OpenAI-Beta"] == "agents=v1" for request in server.requests)
    assert all(EVENT_VERSION_HEADER not in request.headers for request in server.requests)


async def test_nonstreaming_create_omits_event_version_header(sdk: OpenAI | AsyncOpenAI, server: ResultServer) -> None:
    if isinstance(sdk, AsyncOpenAI):
        response = await sdk.beta.agents.sessions.with_raw_response.create(environment={"type": "none"})
    else:
        response = sdk.beta.agents.sessions.with_raw_response.create(environment={"type": "none"})

    assert EVENT_VERSION_HEADER not in response.http_request.headers
    assert response.http_request.headers["OpenAI-Beta"] == "agents=v1"
    assert server.requests == [response.http_request]


@pytest.mark.parametrize("creation", [False, True])
@pytest.mark.parametrize("named", [False, True])
@pytest.mark.parametrize("preceding_error", [False, True])
async def test_private_budget_on_agents_entrypoints(
    sdk: OpenAI | AsyncOpenAI,
    server: ResultServer,
    creation: bool,
    named: bool,
    preceding_error: bool,
) -> None:
    error_payload = {
        "type": "server_error",
        "code": "internal_error",
        "message": "Synthetic domain failure",
        "param": "input",
    }
    events: list[dict[str, object]] = []
    if preceding_error:
        events.append({"type": "error", "session_id": "session_test", "error": error_payload})
    resource = session("budget_reached")
    events.append({"type": "agent.session.budget_reached", "session": resource})
    server.body = (NamedEventBody if named else EventBody)(events)
    if isinstance(sdk, AsyncOpenAI):
        stream = (
            await sdk.beta.agents.sessions.create(
                agent={"model": "test-model"}, environment={"type": "none"}, input="Question", stream=True
            )
            if creation
            else await sdk.beta.agents.sessions.events.stream("session_test")
        )
        async with stream:
            received = [event async for event in stream]
    else:
        stream = (
            sdk.beta.agents.sessions.create(
                agent={"model": "test-model"}, environment={"type": "none"}, input="Question", stream=True
            )
            if creation
            else sdk.beta.agents.sessions.events.stream("session_test")
        )
        with stream:
            received = list(stream)
    assert [event.type for event in received] == (["error"] if preceding_error else []) + [
        "agent.session.budget_reached"
    ]
    assert [event.event_id for event in received] == [str(index) for index in range(len(events))]
    if preceding_error:
        error = received[0]
        assert isinstance(error, AgentSessionErrorEvent)
        assert error.session_id == "session_test"
        assert error.error.model_dump() == error_payload
    snapshot = getattr(received[-1], "session", None)
    assert snapshot is not None
    assert (snapshot["id"] if isinstance(snapshot, dict) else snapshot.id) == "session_test"
    assert server.body.read_count == len(events)
    assert server.body.closed
    assert len(server.requests) == 1
    assert EVENT_VERSION_HEADER not in server.requests[0].headers
    assert server.requests[0].headers["OpenAI-Beta"] == "agents=v1"


@pytest.mark.parametrize("status", ["completed", "failed", "cancelled"])
async def test_budget_boundary_preserves_turn_outcome(
    sdk: OpenAI | AsyncOpenAI, server: ResultServer, creation: bool, status: str
) -> None:
    events: list[dict[str, object]] = [turn_event("created"), message(), turn_event(status), budget()]
    if status == "completed":
        events.append({"type": "agent.session.failed", "session": session("failed")})
    server.body = EventBody(events)
    if status == "completed":
        result = await collect(sdk, creation)
        assert result.output_text == "answer"
        assert result.turn.status == "completed"
    else:
        with pytest.raises(AgentTurnResultError) as exc:
            await collect(sdk, creation, mode="iterate")
        assert exc.value.reason == status
    assert server.body.read_count == 4
    assert server.body.closed


async def test_budget_for_other_session_does_not_end_result_collection(
    sdk: OpenAI | AsyncOpenAI, server: ResultServer, creation: bool
) -> None:
    server.body = EventBody(
        [
            turn_event("created"),
            message(),
            turn_event("completed"),
            budget("session_other"),
            budget(),
            {"type": "agent.session.failed", "session": session("failed")},
        ]
    )
    result = await collect(sdk, creation)
    assert result.output_text == "answer"
    assert result.session_id == "session_test"
    assert server.body.read_count == 5
    assert server.body.closed


async def test_budget_snapshot_before_turn_outcome_keeps_collecting(
    sdk: OpenAI | AsyncOpenAI, server: ResultServer, creation: bool
) -> None:
    server.body = EventBody([turn_event("created"), budget(), message(), turn_event("completed"), budget()])
    result = await collect(sdk, creation)
    assert result.output_text == "answer"
    assert result.turn.status == "completed"
    assert server.body.read_count == 5
    assert server.body.closed


@pytest.mark.parametrize("session_created", [False, True])
async def test_budget_before_root_turn_stops_result_collection(
    sdk: OpenAI | AsyncOpenAI, server: ResultServer, creation: bool, session_created: bool
) -> None:
    events: list[dict[str, object]] = []
    if session_created:
        events.append({"type": "agent.session.created", "session": session()})
    if session_created or not creation:
        events.append(budget("session_other"))
    events.extend(
        [
            {
                "type": "error",
                "session_id": "session_test",
                "error": {"type": "server_error", "message": "Budget exceeded"},
            },
            budget(),
            {"type": "agent.session.failed", "session": session("failed")},
        ]
    )
    server.body = EventBody(events)
    with pytest.raises(AgentTurnResultError) as exc:
        await collect(sdk, creation)
    assert exc.value.reason == "incomplete"
    assert exc.value.session_id == "session_test"
    assert exc.value.turn is None
    assert server.body.read_count == len(events) - 1
    assert server.body.closed


@pytest.mark.parametrize("snapshot", [None, {}, {"id": None}, {"id": ""}, {"id": 123}])
async def test_malformed_private_budget_snapshot_is_not_a_boundary(
    sdk: OpenAI | AsyncOpenAI, server: ResultServer, creation: bool, snapshot: object
) -> None:
    server.body = EventBody(
        [
            {"type": "agent.session.budget_reached", "session": snapshot},
            {"type": "agent.session.failed", "session": session("failed")},
        ]
    )
    with pytest.raises(AgentTurnResultError) as exc:
        await collect(sdk, creation)
    assert exc.value.reason == "failed"
    assert exc.value.session_id == "session_test"
    assert server.body.read_count == 2
    assert server.body.closed
