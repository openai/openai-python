from __future__ import annotations

import httpx2
import pytest

from openai import OpenAI
from openai._compat import PYDANTIC_V1
from openai.lib.beta.agents import session_cyber_access_program
from openai.types.beta.agent_session import RequiredActionSessionRequiredActionResourceMcpApprovalRequest


@pytest.mark.parametrize("mode", ["value", "null", "omitted"])
def test_agent_session_response_fields(mode: str) -> None:
    request = {
        "type": "mcp_tool_call",
        "server_label": "synthetic-server",
        "name": "synthetic-tool" if mode == "value" else None,
        "arguments": {"query": "synthetic-query"} if mode == "value" else None,
        "message": "Synthetic approval",
    }
    session: dict[str, object] = {
        "id": "session_test",
        "object": "agent.session",
        "required_actions": [
            {"type": "mcp_approval_request", "request_id": "request_test", "turn_id": "turn_test", "request": request}
        ],
    }
    turn: dict[str, object] = {"id": "turn_test", "object": "agent.session.turn"}
    if mode != "omitted":
        session["prompt_cache_options"] = {"ttl": "12h"} if mode == "value" else None
        turn["prompt_cache_options"] = {"ttl": "30m"} if mode == "value" else None
    paths: list[str] = []

    def respond(http_request: httpx2.Request) -> httpx2.Response:
        paths.append(http_request.url.path)
        return httpx2.Response(200, json=turn if http_request.url.path.endswith("/turns/turn_test") else session)

    with OpenAI(
        api_key="fake-test-key",
        base_url="https://example.test",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(respond), trust_env=False),
    ) as client:
        actual_session = client.beta.agents.sessions.retrieve("session_test")
        actual_turn = client.beta.agents.sessions.turns.retrieve("turn_test", session_id="session_test")

    assert paths == ["/agents/sessions/session_test", "/agents/sessions/session_test/turns/turn_test"]
    action = actual_session.required_actions[0]
    assert isinstance(action, RequiredActionSessionRequiredActionResourceMcpApprovalRequest)
    assert action.request.name == ("synthetic-tool" if mode == "value" else None)
    assert action.request.arguments == ({"query": "synthetic-query"} if mode == "value" else None)
    if mode == "value":
        assert (actual_session.prompt_cache_options.ttl if actual_session.prompt_cache_options else None) == "12h"
        assert (actual_turn.prompt_cache_options.ttl if actual_turn.prompt_cache_options else None) == "30m"
    else:
        assert actual_session.prompt_cache_options is None
        assert actual_turn.prompt_cache_options is None


@pytest.mark.parametrize(
    "fields, expected",
    [
        ({}, None),
        ({"access_programs": None}, None),
        ({"access_programs": {}}, None),
        ({"access_programs": {"cyber": "daybreak_blue"}}, "daybreak_blue"),
        ({"access_programs": {"cyber": "future_program", "other": True}}, "future_program"),
    ],
)
def test_session_access_programs_preserve_raw_response(fields: dict[str, object], expected: str | None) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/agents/sessions/session_test"
        return httpx2.Response(200, json={"id": "session_test", **fields})

    with OpenAI(
        api_key="test-key",
        base_url="https://example.test",
        http_client=httpx2.Client(transport=httpx2.MockTransport(respond), trust_env=False),
    ) as client:
        session = client.beta.agents.sessions.retrieve("session_test")

    assert session_cyber_access_program(session) == expected
    assert session.model_dump(include={"access_programs"}) == fields
    assert hasattr(session, "access_programs") == ("access_programs" in fields)
    if expected is not None:
        raw = getattr(session, "access_programs", None)
        assert isinstance(raw, dict)
        assert raw["cyber"] == expected
        if not PYDANTIC_V1:
            assert session.model_extra is not None
            assert session.model_extra["access_programs"] is raw
