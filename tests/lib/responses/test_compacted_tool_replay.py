import json
from typing import Any, cast

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.respx2 import MockRouter
from openai.types.beta import BetaResponseInputParam, BetaResponseConfigurationUpdateItem
from openai.types.responses import ResponseInputParam, ResponseConfigurationUpdateItem

from ...conftest import base_url


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
@pytest.mark.parametrize("beta", [False, True], ids=["stable", "beta"])
@pytest.mark.parametrize("operation", ["add", "replace"])
@pytest.mark.parametrize(
    "filters",
    [
        {"type": "in", "key": "refs", "value": [9007199254740993, 3.5, "007"]},
        {
            "type": "and",
            "filters": [
                {"type": "gte", "key": "year", "value": 2025},
                {"type": "eq", "key": "archived", "value": False},
                {"type": "in", "key": "refs", "value": [9007199254740993, 3.5, "007"]},
            ],
        },
    ],
    ids=["comparison", "compound"],
)
async def test_replay_compacted_tool_definitions(
    client: OpenAI,
    async_client: AsyncOpenAI,
    respx2_mock: MockRouter,
    sync: bool,
    beta: bool,
    operation: str,
    filters: dict[str, object],
) -> None:
    entries = [
        {"definition": {"type": "function", "name": "ping", "async": True}},
        {"definition": {"type": "function", "name": "reset", "async": False, "strict": None, "parameters": None}},
        {"definition": {"type": "file_search", "vector_store_ids": ["vs_test"], "filters": filters}},
    ]
    output = [
        {"id": "cmp_123", "type": "compaction", "encrypted_content": "synthetic"},
        {"id": "cnfu_123", "type": "configuration_update", "tools": {operation: entries}},
    ]
    respx2_mock.post("/responses/compact").respond(
        json={"id": "resp_123", "object": "response.compaction", "output": output}
    )
    create = respx2_mock.post("/responses").respond(json={"id": "resp_456", "object": "response", "output": []})

    # Exercise the runtime serializer separately from the typed dictionary conversion below.
    if sync:
        responses = client.beta.responses if beta else client.responses
        compacted = responses.compact(model="test", previous_response_id="resp_previous")
        responses.create(model="test", input=cast(Any, compacted.output))
    else:
        async_responses = async_client.beta.responses if beta else async_client.responses
        compacted = await async_responses.compact(model="test", previous_response_id="resp_previous")
        await async_responses.create(model="test", input=cast(Any, compacted.output))

    # Python equality alone treats false as 0 and integers as equivalent floats.
    expected = json.dumps(output, sort_keys=True)
    assert json.dumps([item.to_dict() for item in compacted.output], sort_keys=True) == expected
    assert json.dumps(json.loads(create.calls.last.request.content)["input"], sort_keys=True) == expected

    if beta:
        beta_history = cast(BetaResponseInputParam, [item.to_dict() for item in compacted.output])
        client.beta.responses.create(model="test", input=beta_history)
    else:
        history = cast(ResponseInputParam, [item.to_dict() for item in compacted.output])
        client.responses.create(model="test", input=history)
    assert json.dumps(json.loads(create.calls.last.request.content)["input"], sort_keys=True) == expected


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
@pytest.mark.parametrize("beta", [False, True], ids=["stable", "beta"])
async def test_reuse_stored_tools(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool, beta: bool
) -> None:
    update = {"id": "cnfu_1", "type": "configuration_update", "tools": {"replace": []}}
    respx2_mock.get("/responses/resp_123/input_items").respond(
        json={"object": "list", "has_more": False, "data": [update]}
    )
    create = respx2_mock.post("/responses").respond(json={"id": "resp_456", "object": "response", "output": []})
    responses = client.beta.responses if beta else client.responses
    async_responses = async_client.beta.responses if beta else async_client.responses
    page = responses.input_items.list("resp_123") if sync else await async_responses.input_items.list("resp_123")
    (stored,) = page.data
    assert isinstance(stored, (ResponseConfigurationUpdateItem, BetaResponseConfigurationUpdateItem))
    assert stored.tools is not None
    for tools in (stored.tools, stored.tools.to_dict()):
        history = cast(Any, [{"type": "configuration_update", "tools": tools}])
        if sync:
            responses.create(model="test", input=history)
        else:
            await async_responses.create(model="test", input=history)
        assert json.loads(create.calls.last.request.content)["input"][0]["tools"] == update["tools"]
