import json

import httpx2
import pytest

from openai import OpenAI
from openai.types.beta import BetaToolDefinitionEntry, BetaIncrementalToolUpdate, BetaResponseConfigurationUpdateItem
from openai.types.responses import ToolDefinitionEntry, IncrementalToolUpdate, ResponseConfigurationUpdateItem


@pytest.mark.parametrize("beta", [False, True])
@pytest.mark.parametrize("strict", [False, True])
def test_compacted_tool_updates_preserve_submitted_functions(beta: bool, strict: bool) -> None:
    entries = [
        {"definition": {"type": "function", "name": "ping"}},
        {
            "definition": {
                "type": "function",
                "name": "lookup",
                "async": True,
                "parameters": {"type": "object"},
                "strict": False,
            }
        },
        {"definition": {"type": "function", "name": "reset", "parameters": None, "strict": None}},
    ]
    update = {"id": "cnfu_123", "type": "configuration_update", "tools": {"add": entries}}
    summary = {"id": "cmp_123", "type": "compaction", "encrypted_content": "synthetic"}

    def handle(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/v1/responses/resp_123/input_items":
            return httpx2.Response(200, json={"object": "list", "has_more": False, "data": [update]})
        assert request.url.path == "/v1/responses/compact"
        assert json.loads(request.content)["previous_response_id"] == "resp_123"
        return httpx2.Response(
            200,
            json={
                "id": "resp_456",
                "object": "response.compaction",
                "created_at": 1,
                "output": [summary, update],
                "usage": {
                    "input_tokens": 2,
                    "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                    "output_tokens": 1,
                    "output_tokens_details": {"reasoning_tokens": 0},
                    "total_tokens": 3,
                },
            },
        )

    with OpenAI(
        api_key="synthetic-key",
        base_url="https://example.invalid/v1",
        http_client=httpx2.Client(transport=httpx2.MockTransport(handle)),
        _strict_response_validation=strict,
    ) as client:
        responses = client.beta.responses if beta else client.responses
        (stored,) = responses.input_items.list("resp_123").data
        result = responses.compact(model="test", previous_response_id="resp_123")
        assert isinstance(result.output[1], type(stored))
        for item in (stored, result.output[1]):
            assert isinstance(item, (ResponseConfigurationUpdateItem, BetaResponseConfigurationUpdateItem))
            assert isinstance(item.tools, (IncrementalToolUpdate, BetaIncrementalToolUpdate))
            assert item.tools.add is not None
            entry = item.tools.add[1]
            assert isinstance(entry, (ToolDefinitionEntry, BetaToolDefinitionEntry))
            function = entry.definition
            assert function.type == "function"
            assert function.strict is False
            assert function.parameters == {"type": "object"}
            assert function.async_ is True
            assert item.to_dict() == update
        assert [item.to_dict() for item in result.output] == [summary, update]
