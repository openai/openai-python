from __future__ import annotations

import json

import httpx2
import pytest

from openai import OpenAI, AsyncOpenAI
from tests.respx2 import MockRouter
from openai.types.beta import AgentSessionExpiredEvent
from tests.lib.streaming.agents.test_streams import Server, EventBody, sdk as sdk, server as server, consume, session
from openai.types.beta.agents.session_create_params import SessionCreateParamsNonStreaming


@pytest.mark.parametrize("mode", ["omitted", "null", "value"])
def test_create_session_expiration(respx2_mock: MockRouter, mode: str) -> None:
    body: SessionCreateParamsNonStreaming = {
        "agent_id": "agent_test",
        "environment": {"type": "none"},
        "input": "Hello",
    }
    snapshot = session()
    if mode != "omitted":
        body["expires_after"] = {"anchor": "last_active_at", "minutes": 7201} if mode == "value" else None
        snapshot["expires_after"] = body["expires_after"]

    route = respx2_mock.post("https://example.test/v1/agents/sessions").mock(
        return_value=httpx2.Response(200, json=snapshot)
    )
    with OpenAI(
        base_url="https://example.test/v1",
        api_key="test-key",
        http_client=httpx2.Client(trust_env=False),
    ) as client:
        result = client.beta.agents.sessions.create(**body)

    assert route.call_count == 1
    assert json.loads(route.calls.last.request.content) == body
    assert ("expires_after" in result.model_fields_set) == (mode != "omitted")
    if mode == "value":
        policy = result.expires_after
        assert ((policy.anchor, policy.minutes) if policy is not None else None) == ("last_active_at", 7201)
    else:
        assert result.expires_after is None


@pytest.mark.parametrize("strict", [False, True])
async def test_session_expired_before_stream_closes(sdk: OpenAI | AsyncOpenAI, server: Server, strict: bool) -> None:
    sdk._strict_response_validation = strict
    snapshot = session()
    snapshot["expires_after"] = {"anchor": "last_active_at", "minutes": 7201}
    server.body = EventBody([{"type": "agent.session.expired", "event_id": "event_test", "session": snapshot}])

    if isinstance(sdk, AsyncOpenAI):
        async with await sdk.beta.agents.sessions.events.stream("session_test") as async_stream:
            events = [event async for event in async_stream]
    else:
        with sdk.beta.agents.sessions.events.stream("session_test") as stream:
            events = list(stream)

    (expired,) = events
    assert isinstance(expired, AgentSessionExpiredEvent)
    assert expired.type == "agent.session.expired"
    assert expired.event_id == "event_test"
    assert expired.session.id == "session_test"
    assert expired.session.expires_after is not None
    assert expired.session.expires_after.minutes == 7201
    assert server.body.closed


async def test_managed_stream_ends_on_expiration(sdk: OpenAI | AsyncOpenAI, server: Server) -> None:
    server.body = EventBody([{"type": "agent.session.expired", "session": session()}])
    (expired,) = await consume(sdk, input="Hello")
    assert isinstance(expired, AgentSessionExpiredEvent)
    assert expired.session.id == "session_test"
    assert server.body.closed


async def test_other_session_expiration_does_not_mask_early_eof(sdk: OpenAI | AsyncOpenAI, server: Server) -> None:
    server.body = EventBody([{"type": "agent.session.expired", "session": {**session(), "id": "session_other"}}])
    with pytest.raises(RuntimeError, match="Session event stream ended before"):
        await consume(sdk, input="Hello")
    assert server.body.closed
