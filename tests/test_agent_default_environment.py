from __future__ import annotations

import json
from copy import deepcopy
from typing import cast
from typing_extensions import assert_type

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.respx2 import MockRouter
from openai.types.beta import AgentSession
from openai.types.beta.agent_update_params import AgentUpdateParams
from openai.types.beta.agents.session_create_params import (
    Agent as SessionAgent,
    SessionCreateParamsStreaming,
    SessionCreateParamsNonStreaming,
)

from .conftest import base_url
from .lib.streaming.agents.test_streams import session

pytestmark = [
    pytest.mark.respx2(base_url=base_url),
    pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"]),
]

response_decoders = pytest.mark.parametrize(
    ("client", "async_client"), [(False, False), (True, True)], indirect=True, ids=["default", "strict"]
)

SESSION_REQUESTS: list[SessionCreateParamsNonStreaming] = [
    {"agent_id": "agent_test", "input": "Hello"},
    {
        "agent_id": "agent_test",
        "environment": {"type": "none"},
        "input": "Hello",
        "agent": {"multi_agent": {"enabled": True, "max_concurrent_subagents": 2}},
    },
]


@pytest.mark.parametrize("params", SESSION_REQUESTS, ids=["inherit", "explicit-none"])
async def test_session_create_body(
    client: OpenAI,
    async_client: AsyncOpenAI,
    respx2_mock: MockRouter,
    sync: bool,
    params: SessionCreateParamsNonStreaming,
) -> None:
    route = respx2_mock.post("/agents/sessions").respond(json=session())
    expected = deepcopy(params)
    if sync:
        created = client.beta.agents.sessions.create(**params)
    else:
        created = await async_client.beta.agents.sessions.create(**params)

    assert_type(created, AgentSession)
    assert created.id == "session_test"
    assert json.loads(route.calls.last.request.content) == expected


def saved_agent() -> dict[str, object]:
    agent = session()["agent"]
    assert isinstance(agent, dict)
    return {
        **agent,
        "model": "gpt-5",
        "name": None,
        "instructions": "Use metric units.",
        "reasoning": {"effort": "medium", "summary": "auto"},
        "multi_agent": {"enabled": False, "max_concurrent_subagents": None},
    }


@response_decoders
@pytest.mark.parametrize("case", ["configured", "null-skills", "omitted-skills"])
async def test_retrieve_hosted_default_environment(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool, case: str
) -> None:
    hosted: dict[str, object] = {
        "type": "openai_hosted",
        "packages": {"npm": [], "python": [], "system": []},
        "container_size": None,
        "desktop": None,
        "network": None,
        "setup_commands": None,
    }
    if case == "configured":
        hosted.update(
            container_size="large",
            desktop={"enabled": True},
            network={"access": "restricted", "allowed_domains": ["reports.example.test"]},
            skills=[
                {"type": "skill_reference", "skill_id": "skill_reports", "version": "7"},
                {"type": "skill_reference", "skill_id": "skill_charts", "version": None},
            ],
            setup_commands=[{"command": "pwd", "cwd": "/workspace/reports"}, {"command": "date", "cwd": None}],
        )
    elif case == "null-skills":
        hosted["skills"] = None

    expected = deepcopy(hosted)
    respx2_mock.get("/agents/agent_test").respond(json={**saved_agent(), "default_environment": hosted})
    if sync:
        saved = client.beta.agents.retrieve("agent_test")
    else:
        saved = await async_client.beta.agents.retrieve("agent_test")

    env = saved.default_environment
    assert env is not None and env.type == "openai_hosted"
    assert env.to_dict(exclude_unset=True) == expected
    if case == "configured":
        assert env.container_size == "large"
        assert env.desktop is not None and env.desktop.enabled is True
        assert env.network is not None and env.network.access == "restricted"
        assert env.network.allowed_domains == ["reports.example.test"]
        assert env.skills is not None
        assert [skill.version for skill in env.skills] == ["7", None]
        assert env.setup_commands is not None
        assert [command.cwd for command in env.setup_commands] == ["/workspace/reports", None]
    else:
        assert env.container_size is None
        assert env.desktop is None
        assert env.network is None
        assert env.skills is None
        assert env.setup_commands is None


async def test_replay_retrieved_agent(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool
) -> None:
    resource = {**saved_agent(), "default_environment": {"type": "none"}}
    expected = {"agent": deepcopy(resource), "input": "Hello"}
    respx2_mock.get("/agents/agent_test").respond(json=resource)
    create = respx2_mock.post("/agents/sessions").respond(json={**session(), "agent": resource})
    if sync:
        saved = client.beta.agents.retrieve("agent_test")
    else:
        saved = await async_client.beta.agents.retrieve("agent_test")

    assert saved.default_environment is not None and saved.default_environment.type == "none"
    assert saved.text.format.type == "text" and not saved.tools
    params: SessionCreateParamsNonStreaming = {
        "input": "Hello",
        "agent": {
            "id": saved.id,
            "object": saved.object,
            "created_at": saved.created_at,
            "updated_at": saved.updated_at,
            "name": saved.name,
            "model": saved.model,
            "instructions": saved.instructions,
            "metadata": saved.metadata,
            "reasoning": {"effort": saved.reasoning.effort, "summary": saved.reasoning.summary},
            "text": {"format": {"type": saved.text.format.type}, "verbosity": saved.text.verbosity},
            "service_tier": saved.service_tier,
            "tools": [],
            "default_environment": {"type": saved.default_environment.type},
            "multi_agent": {
                "enabled": saved.multi_agent.enabled,
                "max_concurrent_subagents": saved.multi_agent.max_concurrent_subagents,
            },
        },
    }
    if sync:
        client.beta.agents.sessions.create(**params)
    else:
        await async_client.beta.agents.sessions.create(**params)

    assert json.loads(create.calls.last.request.content) == expected


@response_decoders
async def test_replay_json_schema_via_to_dict(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool
) -> None:
    schema = {
        "type": "object",
        "properties": {"temperature_c": {"type": "number"}},
        "required": ["temperature_c"],
        "additionalProperties": False,
    }
    resource = {
        **saved_agent(),
        "default_environment": {"type": "none"},
        "text": {"format": {"type": "json_schema", "schema": schema}, "verbosity": "low"},
    }
    expected = {"agent": deepcopy(resource), "input": "Hello"}
    respx2_mock.get("/agents/agent_test").respond(json=resource)
    create = respx2_mock.post("/agents/sessions").respond(json=session())

    if sync:
        saved = client.beta.agents.retrieve("agent_test")
        client.beta.agents.sessions.create(agent=cast(SessionAgent, saved.to_dict()), input="Hello")
    else:
        saved = await async_client.beta.agents.retrieve("agent_test")
        await async_client.beta.agents.sessions.create(agent=cast(SessionAgent, saved.to_dict()), input="Hello")

    assert json.loads(create.calls.last.request.content) == expected


async def test_stream_without_explicit_environment(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool
) -> None:
    event = {"type": "agent.session.created", "event_id": "event_test", "session": session()}
    route = respx2_mock.post("/agents/sessions").respond(
        headers={"content-type": "text/event-stream"}, content=f"data: {json.dumps(event)}\n\n"
    )
    params: SessionCreateParamsStreaming = {"agent_id": "agent_test", "stream": True, "input": "Hello"}
    expected = deepcopy(params)
    if sync:
        with client.beta.agents.sessions.create(**params) as stream:
            event_ids = [item.event_id for item in stream]
    else:
        async with await async_client.beta.agents.sessions.create(**params) as async_stream:
            event_ids = [item.event_id async for item in async_stream]

    assert event_ids == ["event_test"]
    assert json.loads(route.calls.last.request.content) == expected


@response_decoders
@pytest.mark.parametrize(
    ("params", "fields"),
    [
        ({}, {}),
        ({}, {"default_environment": {"type": "none"}}),
        ({"default_environment": None}, {"default_environment": None}),
    ],
    ids=["absent", "keep", "clear"],
)
async def test_update_default_environment(
    client: OpenAI,
    async_client: AsyncOpenAI,
    respx2_mock: MockRouter,
    sync: bool,
    params: AgentUpdateParams,
    fields: dict[str, object],
) -> None:
    route = respx2_mock.post("/agents/agent_test").respond(json={**saved_agent(), **fields})
    expected = deepcopy(params)
    if sync:
        updated = client.beta.agents.update("agent_test", **params)
    else:
        updated = await async_client.beta.agents.update("agent_test", **params)

    assert json.loads(route.calls.last.request.content) == expected
    assert ("default_environment" in updated.model_fields_set) == ("default_environment" in fields)
    if fields.get("default_environment") is None:
        assert updated.default_environment is None
    else:
        assert updated.default_environment is not None
        assert updated.default_environment.type == "none"
