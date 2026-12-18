from __future__ import annotations

import json
from typing import Iterable, cast

import pytest
import pydantic
from pydantic import Field, BaseModel

from openai import NOT_GIVEN, OpenAI, AsyncOpenAI, BadRequestError, omit, pydantic_responses_function_tool
from tests.respx2 import Route, MockRouter
from openai._compat import PYDANTIC_V1
from openai.types.beta import BetaToolUpdateParam
from openai._utils._json import openapi_dumps
from openai.types.responses import (
    FunctionTool,
    ToolUpdateParam,
    ReplaceToolUpdate,
    NamespaceToolParam,
    ResponseInputParam,
    ToolReferenceEntry,
    ToolDefinitionEntry,
    FunctionToolReference,
    FunctionToolReferenceParam,
    ResponseConfigurationUpdateItem,
    ResponseConfigurationUpdateItemParamParam,
)
from openai.types.responses.tool_definition import Function
from openai.types.responses.namespace_tool_param import ToolFunction

from ...conftest import base_url
from .test_commentary_parsing import _events, _message, _response


class City(BaseModel):
    city: str


class CallerUpdate(BaseModel):
    entries: list[object] = Field(alias="replace")


class CallerItem(BaseModel):
    kind: str = Field(alias="type")
    changes: CallerUpdate = Field(alias="tools")


LOOKUP: FunctionToolReferenceParam = {"type": "function", "name": "lookup"}
ZIP: ToolFunction = {
    "type": "function",
    "name": "lookup",
    "strict": True,
    "parameters": {
        "type": "object",
        "properties": {"zip": {"type": "string"}},
        "required": ["zip"],
        "additionalProperties": False,
    },
}
ADD: ToolUpdateParam = {"add": [{"definition": ZIP}]}
REMOVE: ToolUpdateParam = {"remove": [LOOKUP]}
RESTORE: ToolUpdateParam = {"add": [{"reference": LOOKUP}]}
PREVIOUS = FunctionTool(type="function", name="lookup", strict=True, parameters={"type": "object"})
ENTRY = ToolDefinitionEntry(
    definition=Function(type="function", name="lookup", strict=True, parameters=ZIP.get("parameters"))
)
REPLACEMENT = ReplaceToolUpdate(replace=[ENTRY])
REFERENCE = FunctionToolReference(type="function", name="lookup")


def _override_input(*updates: object) -> dict[str, list[object]]:
    return {"input": [{"type": "configuration_update", "tools": update} for update in updates]}


def _wrapped_array(*items: object) -> object:
    # Pydantic v1 has no RootModel. A tuple sends the same JSON array there.
    return items if PYDANTIC_V1 else pydantic.RootModel[list[object]](list(items))


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client", [False], indirect=True)
@pytest.mark.parametrize("replace", [False, True], ids=["add", "replace"])
def test_function_helper_in_typed_updates(client: OpenAI, respx2_mock: MockRouter, replace: bool) -> None:
    helper = pydantic_responses_function_tool(City, name="lookup")
    update: ToolUpdateParam
    beta_update: BetaToolUpdateParam
    if replace:
        update = {"replace": [{"definition": helper}]}
        beta_update = {"replace": [{"definition": helper}]}
    else:
        update = {"add": [{"definition": helper}]}
        beta_update = {"add": [{"definition": helper}]}

    call = {"id": "fc_test", "call_id": "c", "type": "function_call", "name": "lookup", "arguments": '{"city":"Paris"}'}
    route = respx2_mock.post("/responses").respond(json=_response([call]))
    result = client.responses.parse(model="test", input=[{"type": "configuration_update", "tools": update}])
    item = result.output[0]
    assert item.type == "function_call"
    assert item.parsed_arguments == City(city="Paris")

    client.beta.responses.create(model="test", input=[{"type": "configuration_update", "tools": beta_update}])
    for sent in route.calls:
        assert json.loads(sent.request.content)["input"] == [{"type": "configuration_update", "tools": update}]


def _mock_lookup(respx2_mock: MockRouter, streaming: bool, arguments: str) -> Route:
    call = {"id": "fc_test", "call_id": "c", "type": "function_call", "name": "lookup", "arguments": arguments}
    route = respx2_mock.post("/responses")
    if streaming:
        events = [
            {"type": "response.created", "response": _response([])},
            {"type": "response.completed", "response": _response([call])},
        ]
        body = "".join(f"data: {json.dumps({**event, 'sequence_number': n})}\n\n" for n, event in enumerate(events))
        route.respond(text=body, headers={"content-type": "text/event-stream"})
    else:
        route.respond(json=_response([call]))
    return route


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
@pytest.mark.parametrize(
    "streaming,answer",
    [(False, "Done"), (True, "Done"), (True, '{"zip":"90210"}')],
    ids=["parse", "stream", "stream-schema"],
)
@pytest.mark.parametrize("representation", ["dictionary", "compacted", "text", "format"])
async def test_tool_update_resets_text_parser(
    client: OpenAI,
    async_client: AsyncOpenAI,
    respx2_mock: MockRouter,
    sync: bool,
    streaming: bool,
    answer: str,
    representation: str,
) -> None:
    update: ResponseConfigurationUpdateItemParamParam = {
        "id": "cnfu_1",
        "type": "configuration_update",
        "tools": {"replace": []},
        "text": {"format": {"type": "text"}},
    }
    if answer != "Done":
        update["text"] = {"format": {"type": "json_schema", "name": "PostalCode", "schema": {"type": "object"}}}
    history: ResponseInputParam = [update]
    extra: dict[str, object] | None = None
    if representation != "dictionary":
        respx2_mock.post("/responses/compact").respond(
            json={"id": "resp_123", "object": "response.compaction", "output": history}
        )
        (stored,) = client.responses.compact(model="test", previous_response_id="resp_previous").output
        assert isinstance(stored, ResponseConfigurationUpdateItem) and stored.text is not None
        if representation == "compacted":
            extra = {"input": [stored]}
        else:
            text = stored.text if representation == "text" else {"format": stored.text.format}
            extra = {"input": [{**update, "text": text}]}
    initial = "ignored" if extra else history
    route = respx2_mock.post("/responses")
    if streaming:
        events = _events("Working", answer)
        body = "".join(f"data: {json.dumps({**event, 'sequence_number': n})}\n\n" for n, event in enumerate(events))
        route.respond(text=body, headers={"content-type": "text/event-stream"})
    else:
        route.respond(json=_response([_message(answer)]))

    if sync:
        if streaming:
            with client.responses.stream(model="test", input=initial, text_format=City, extra_body=extra) as stream:
                result = stream.get_final_response()
        else:
            result = client.responses.parse(model="test", input=initial, text_format=City, extra_body=extra)
    elif streaming:
        async with async_client.responses.stream(
            model="test", input=initial, text_format=City, extra_body=extra
        ) as async_stream:
            result = await async_stream.get_final_response()
    else:
        result = await async_client.responses.parse(model="test", input=initial, text_format=City, extra_body=extra)

    sent = json.loads(route.calls.last.request.content)
    assert sent["text"]["format"]["name"] == "City"
    assert sent["input"] == history
    assert result.output_text.endswith(answer)
    assert result.output_parsed is None


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client", [False], indirect=True)
@pytest.mark.parametrize("streaming", [False, True], ids=["parse", "stream"])
def test_restore_additional_tools_parser(client: OpenAI, respx2_mock: MockRouter, streaming: bool) -> None:
    helper = pydantic_responses_function_tool(City, name="lookup")
    history: ResponseInputParam = [
        {"type": "additional_tools", "role": "developer", "tools": iter([helper])},
        {"type": "configuration_update", "tools": REMOVE},
        {"type": "configuration_update", "tools": RESTORE},
    ]
    route = _mock_lookup(respx2_mock, streaming, '{"city":"Paris"}')
    if streaming:
        with client.responses.stream(model="test", input=history) as stream:
            result = stream.get_final_response()
    else:
        result = client.responses.parse(model="test", input=history)

    sent = json.loads(route.calls.last.request.content)
    assert sent["input"] == [{"type": "additional_tools", "role": "developer", "tools": [helper]}, *history[1:]]
    item = result.output[0]
    assert item.type == "function_call"
    assert isinstance(item.parsed_arguments, City)
    assert item.parsed_arguments == City(city="Paris")


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
@pytest.mark.parametrize("streaming", [False, True], ids=["parse", "stream"])
@pytest.mark.parametrize(
    "initial,changes,extra_body,expected",
    [
        pytest.param(False, [ADD], None, {"zip": "90210"}, id="add"),
        pytest.param(True, [ADD], None, {"zip": "90210"}, id="redefine"),
        pytest.param(True, [{"replace": [{"definition": ZIP}]}], None, {"zip": "90210"}, id="replace"),
        pytest.param(True, [{"replace": []}], None, None, id="clear"),
        pytest.param(True, [REMOVE], None, None, id="remove"),
        pytest.param(True, [REMOVE, RESTORE], None, City(city="Paris"), id="restore-model"),
        pytest.param(True, [ADD, {"replace": []}, RESTORE], None, {"zip": "90210"}, id="restore-latest"),
        pytest.param(
            False,
            [],
            {
                "input": [
                    {
                        "type": "additional_tools",
                        "role": "developer",
                        "tools": [pydantic_responses_function_tool(City, name="lookup")],
                    },
                    *_override_input(ADD, REMOVE, RESTORE)["input"],
                ]
            },
            {"zip": "90210"},
            id="restore-redefined-additional-tool",
        ),
        pytest.param(True, [{"add": [{"definition": LOOKUP}]}], None, None, id="strict-omitted"),
        pytest.param(
            True, [{"replace": [{"reference": LOOKUP}]}], {"tools": [ZIP]}, {"zip": "90210"}, id="override-reference"
        ),
        pytest.param(True, [], {"tools": []}, None, id="override-empty"),
        pytest.param(True, [], {"tools": NOT_GIVEN}, City(city="Paris"), id="tools-not-given"),
        pytest.param(True, [], {"tools": omit}, None, id="tools-omit"),
        pytest.param(True, [REMOVE], {"input": NOT_GIVEN}, None, id="input-not-given"),
        pytest.param(True, [REMOVE], {"input": omit}, City(city="Paris"), id="input-omit"),
        pytest.param(
            True,
            [],
            _override_input(CallerUpdate(replace=[{"definition": ZIP}])),
            {"zip": "90210"},
            id="caller-update",
        ),
        pytest.param(
            True,
            [],
            {"input": [CallerItem(type="configuration_update", tools=CallerUpdate(replace=[{"definition": ZIP}]))]},
            {"zip": "90210"},
            id="aliased-item",
        ),
        pytest.param(
            True, [], _override_input({"replace": [{"definition": ZIP}]}), {"zip": "90210"}, id="aliased-item-dict"
        ),
        pytest.param(
            True,
            [],
            {"input": _wrapped_array({"type": "configuration_update", "tools": {"replace": [{"definition": ZIP}]}})},
            {"zip": "90210"},
            id="wrapped-input",
        ),
        pytest.param(
            True,
            [],
            _override_input({"replace": _wrapped_array({"definition": ZIP})}),
            {"zip": "90210"},
            id="wrapped-replace",
        ),
        pytest.param(True, [], {"tools": _wrapped_array(PREVIOUS)}, {"zip": "90210"}, id="wrapped-tools"),
        pytest.param(True, [RESTORE], {"tools": [PREVIOUS]}, {"zip": "90210"}, id="override-model"),
        pytest.param(True, [RESTORE], {"tools": [PREVIOUS.to_dict()]}, {"zip": "90210"}, id="override-dict"),
        pytest.param(True, [], _override_input(REPLACEMENT), {"zip": "90210"}, id="stored-update"),
        pytest.param(True, [], _override_input(REPLACEMENT.to_dict()), {"zip": "90210"}, id="stored-dict"),
        pytest.param(True, [], _override_input({"replace": [ENTRY]}), {"zip": "90210"}, id="stored-entry"),
        pytest.param(
            True,
            [],
            _override_input({"replace": [{"definition": ENTRY.definition}]}),
            {"zip": "90210"},
            id="stored-definition",
        ),
        pytest.param(True, [], _override_input({"remove": [REFERENCE]}), None, id="stored-remove"),
        pytest.param(
            True,
            [],
            _override_input(REMOVE, {"add": [{"reference": REFERENCE}]}),
            City(city="Paris"),
            id="stored-reference",
        ),
        pytest.param(
            True,
            [],
            _override_input(REMOVE, {"add": [ToolReferenceEntry(reference=REFERENCE)]}),
            City(city="Paris"),
            id="stored-reference-entry",
        ),
        pytest.param(
            False,
            [RESTORE],
            {"tools": [pydantic_responses_function_tool(City, name="lookup")]},
            City(city="Paris"),
            id="override-helper",
        ),
        pytest.param(
            True,
            [],
            {"input": ({"type": "configuration_update", "tools": {"replace": [{"definition": ZIP}]}},)},
            {"zip": "90210"},
            id="override-tuple",
        ),
    ],
)
async def test_parse_with_tool_updates(
    client: OpenAI,
    async_client: AsyncOpenAI,
    respx2_mock: MockRouter,
    sync: bool,
    streaming: bool,
    initial: bool,
    changes: list[ToolUpdateParam],
    extra_body: dict[str, object] | None,
    expected: object,
) -> None:
    tools = [pydantic_responses_function_tool(City, name="lookup")] if initial else []
    history: ResponseInputParam = [{"type": "configuration_update", "tools": change} for change in changes]
    arguments = '{"city":"Paris"}' if isinstance(expected, City) else '{"zip":"90210"}'
    route = _mock_lookup(respx2_mock, streaming, arguments)

    if sync:
        if streaming:
            with client.responses.stream(model="test", input=history, tools=tools, extra_body=extra_body) as stream:
                result = stream.get_final_response()
        else:
            result = client.responses.parse(model="test", input=history, tools=tools, extra_body=extra_body)
    elif streaming:
        async with async_client.responses.stream(
            model="test", input=history, tools=tools, extra_body=extra_body
        ) as async_stream:
            result = await async_stream.get_final_response()
    else:
        result = await async_client.responses.parse(model="test", input=history, tools=tools, extra_body=extra_body)

    sent = json.loads(route.calls.last.request.content)
    for key, original in (("tools", tools), ("input", history)):
        override = (extra_body or {}).get(key, NOT_GIVEN)
        if override is omit:
            assert key not in sent
        else:
            assert sent[key] == json.loads(openapi_dumps(original if override is NOT_GIVEN else override))
    item = result.output[0]
    assert item.type == "function_call"
    if isinstance(expected, City):
        assert isinstance(item.parsed_arguments, City)
    assert item.parsed_arguments == expected


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client", [False], indirect=True)
@pytest.mark.parametrize("restore", [False, True])
@pytest.mark.parametrize("override", [False, True], ids=["input", "extra_body"])
def test_namespace_member_updates_preserve_one_shot_inputs(
    client: OpenAI, respx2_mock: MockRouter, restore: bool, override: bool
) -> None:
    group: NamespaceToolParam = {"type": "namespace", "name": "places", "description": "Places", "tools": iter([ZIP])}
    member: FunctionToolReferenceParam = {**LOOKUP, "namespace": "places"}
    updates: list[ToolUpdateParam] = [{"add": iter([{"definition": group}])}, {"remove": [member]}]
    if restore:
        updates.append({"add": [{"reference": member}]})
    history: ResponseInputParam = [{"type": "configuration_update", "tools": change} for change in updates]
    call = {"id": "fc_test", "call_id": "c", "type": "function_call", "name": "lookup", "arguments": '{"zip":"90210"}'}
    route = respx2_mock.post("/responses").respond(json=_response([{**call, "namespace": "places"}]))

    result = client.responses.parse(
        model="test", input="ignored" if override else history, extra_body={"input": history} if override else None
    )

    sent = json.loads(route.calls.last.request.content)
    assert "tools" not in sent
    assert sent["input"][0]["tools"]["add"] == [{"definition": {**group, "tools": [ZIP]}}]
    item = result.output[0]
    assert item.type == "function_call"
    assert item.parsed_arguments == ({"zip": "90210"} if restore else None)


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client", [False], indirect=True)
@pytest.mark.parametrize("restore_group", [False, True])
def test_repeated_namespace_updates_select_only_active_parsers(
    client: OpenAI, respx2_mock: MockRouter, restore_group: bool
) -> None:
    namespace = {"type": "namespace", "name": "places"}
    group = {**namespace, "description": "Places", "tools": [ZIP, {**ZIP, "name": "other"}]}
    member = {**LOOKUP, "namespace": "places"}
    updates = [{"remove": [member]}, {"add": [{"reference": member}]}] * 100
    updates.append({"replace": [{"reference": {**member, "name": "other"}}]})
    if restore_group:
        updates.append({"remove": [member]})
        updates.append({"add": [{"reference": namespace}]})
    body = {"tools": [group], **_override_input(*updates)}
    calls = [
        {"id": name, "call_id": name, "type": "function_call", "name": name, "namespace": "places", "arguments": "{}"}
        for name in ("lookup", "other")
    ]
    route = respx2_mock.post("/responses").respond(json=_response(calls))

    result = client.responses.parse(model="test", input="ignored", extra_body=body)

    sent = json.loads(route.calls.last.request.content)
    assert sent["tools"] == body["tools"]
    assert sent["input"] == body["input"]
    assert [item.parsed_arguments for item in result.output if item.type == "function_call"] == [
        {} if restore_group else None,
        {},
    ]


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client", [False], indirect=True)
@pytest.mark.parametrize("in_update", [False, True], ids=["tools", "input"])
@pytest.mark.parametrize("members", [[PREVIOUS], _wrapped_array(PREVIOUS)], ids=["list", "wrapped-members"])
def test_namespace_with_stored_member(
    client: OpenAI, respx2_mock: MockRouter, in_update: bool, members: object
) -> None:
    group = {"type": "namespace", "name": "places", "description": "Places", "tools": members}
    extra_body = _override_input({"add": [{"definition": group}]}) if in_update else {"tools": [group]}
    call = {"id": "fc_test", "call_id": "c", "type": "function_call", "name": "lookup", "arguments": '{"zip":"90210"}'}
    route = respx2_mock.post("/responses").respond(json=_response([{**call, "namespace": "places"}]))

    result = client.responses.parse(model="test", input="ignored", extra_body=extra_body)

    sent = json.loads(route.calls.last.request.content)
    sent_group = sent["input"][0]["tools"]["add"][0]["definition"] if in_update else sent["tools"][0]
    assert sent_group == {**group, "tools": [PREVIOUS.to_dict()]}
    item = result.output[0]
    assert item.type == "function_call"
    assert item.parsed_arguments == {"zip": "90210"}


@pytest.mark.skipif(PYDANTIC_V1, reason="Pydantic 2 serializes Iterable fields as one-shot iterators")
@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client", [False], indirect=True)
@pytest.mark.parametrize("streaming", [False, True], ids=["parse", "stream"])
def test_nested_definition_preserves_allowed_callers(client: OpenAI, respx2_mock: MockRouter, streaming: bool) -> None:
    class Definition(BaseModel):
        type: str
        name: str
        allowed_callers: Iterable[str]

    definition = Definition(type="function", name="lookup", allowed_callers=["direct"])
    extra = _override_input({"add": [{"definition": definition}]})
    route = respx2_mock.post("/responses")
    if streaming:
        events = [
            {"type": "response.created", "sequence_number": 0, "response": _response([])},
            {"type": "response.completed", "sequence_number": 1, "response": _response([])},
        ]
        route.respond(
            text="".join(f"data: {json.dumps(event)}\n\n" for event in events),
            headers={"content-type": "text/event-stream"},
        )
        with client.responses.stream(model="test", input=[], extra_body=extra) as stream:
            stream.get_final_response()
    else:
        route.respond(json=_response([]))
        client.responses.parse(model="test", input=[], extra_body=extra)

    expected = {"type": "function", "name": "lookup", "allowed_callers": ["direct"]}
    assert (
        json.loads(route.calls.last.request.content)["input"]
        == _override_input({"add": [{"definition": expected}]})["input"]
    )


@pytest.mark.respx2(base_url=base_url)
def test_invalid_updates_are_forwarded_to_the_api(client: OpenAI, respx2_mock: MockRouter) -> None:
    updates = {"replace": None, "add": {"definition": LOOKUP}, "remove": [None]}
    history = cast(ResponseInputParam, [{"type": "configuration_update", "tools": updates}])
    route = respx2_mock.post("/responses").respond(400, json={"error": {"message": "Invalid tool update"}})
    with pytest.raises(BadRequestError, match="Invalid tool update"):
        client.responses.parse(model="test", input=history)
    assert json.loads(route.calls.last.request.content)["input"] == history
