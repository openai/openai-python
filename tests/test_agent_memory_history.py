from __future__ import annotations

import httpx2
import pytest

from openai import OpenAI
from tests.respx2 import MockRouter

BASE_URL = "https://example.test/v1"
pytestmark = pytest.mark.respx2(base_url=BASE_URL, assert_all_called=True)


def mock_store_pages(router: MockRouter, path: str, rows: list[dict[str, object]]) -> None:
    first = {"object": "page", "data": [], "next": "resume", "has_more": True}
    router.get(path, params__eq={}).mock(side_effect=[httpx2.Response(200, json=first)])
    router.get(path, params__eq={"page": "resume"}).respond(
        json={"object": "page", "data": rows, "next": None, "has_more": False}
    )


@pytest.mark.parametrize("kind", ["memory", "history"])
def test_stores_continue_past_empty_pages(respx2_mock: MockRouter, kind: str) -> None:
    mock_store_pages(
        respx2_mock,
        f"/agents/{kind}_stores",
        [
            {"id": "named", "created_at": 1, "name": "Research", "metadata": {"team": "science"}},
            {"id": "unnamed", "created_at": 2, "name": None, "metadata": None},
        ],
    )
    with OpenAI(base_url=BASE_URL, api_key="test-key", http_client=httpx2.Client(trust_env=False)) as client:
        agents = client.beta.agents
        page = agents.memory_stores.list() if kind == "memory" else agents.history_stores.list()
        assert [(store.name, store.metadata) for store in page] == [("Research", {"team": "science"}), (None, None)]


@pytest.mark.parametrize("mode", ["value", "null", "omitted_alias"])
def test_agent_and_history_session_tools(respx2_mock: MockRouter, mode: str) -> None:
    memory_id = "mem_test" if mode == "value" else None
    history_id = "hist_test" if mode == "value" else None
    instructions = "Remember preferences" if mode == "value" else None
    memory = {"type": "memory", "store_id": memory_id, "instructions": instructions}
    if mode != "omitted_alias":
        memory["memory_store_id"] = memory_id
    agent = {"tools": [memory, {"type": "history", "store_id": history_id}]}
    respx2_mock.get("/agents/agent_test").respond(json=agent)
    mock_store_pages(respx2_mock, "/agents/history_stores/hist_test/sessions", [{"agent": agent}])

    with OpenAI(base_url=BASE_URL, api_key="test-key", http_client=httpx2.Client(trust_env=False)) as client:
        saved = client.beta.agents.retrieve("agent_test")
        (session,) = client.beta.agents.history_stores.sessions.list("hist_test")
    for tools in (saved.tools, session.agent.tools):
        memory_tool, history_tool = tools
        assert memory_tool.type == "memory"
        assert memory_tool.store_id == memory_id
        assert memory_tool.memory_store_id == memory_id
        assert memory_tool.instructions == instructions
        assert history_tool.type == "history"
        assert history_tool.store_id == history_id


def test_notes_continue_after_the_last_id(respx2_mock: MockRouter) -> None:
    path = "/agents/memory_stores/mem_test/notes"
    notes = [{"id": key, "path": key, "revision": 1, "created_at": 1, "updated_at": 1} for key in ("a", "b")]
    first = {"object": "list", "data": notes, "first_id": "a", "last_id": "b", "has_more": True}
    respx2_mock.get(path, params__eq={}).mock(side_effect=[httpx2.Response(200, json=first)])
    respx2_mock.get(path, params__eq={"after": "b"}).respond(
        json={"object": "list", "data": [], "first_id": None, "last_id": None, "has_more": False}
    )
    with OpenAI(base_url=BASE_URL, api_key="test-key", http_client=httpx2.Client(trust_env=False)) as client:
        assert [item.id for item in client.beta.agents.memory_stores.notes.list("mem_test")] == ["a", "b"]
