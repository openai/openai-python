from __future__ import annotations

import json
from typing import Literal, Annotated
from typing_extensions import TypeVar

import pytest
from pydantic import Field, BaseModel, ValidationError
from inline_snapshot import snapshot

from openai import OpenAI, AsyncOpenAI
from tests.respx2 import MockRouter
from openai._types import omit
from openai._utils import assert_signatures_in_sync
from openai._compat import PYDANTIC_V1, model_json_schema
from openai._models import construct_type, construct_type_unchecked
from openai.types.responses import (
    Response,
    ParsedResponse,
    FunctionToolParam,
    ResponseStreamEvent,
    ResponseCreatedEvent,
    ResponseCompletedEvent,
    ResponseTextDeltaEvent,
    ResponseOutputItemAddedEvent,
    response_create_params,
)
from openai.lib._parsing._responses import parse_response
from openai.lib._response_resources import retrieve_parsed, async_retrieve_parsed
from openai.lib.streaming.responses._responses import ResponseStreamState

from ...conftest import base_url
from ..snapshots import make_snapshot_request

_T = TypeVar("_T")

# all the snapshots in this file are auto-generated from the live API
#
# you can update them with
#
# `OPENAI_LIVE=1 pytest --inline-snapshot=fix -p no:xdist -o addopts=""`


@pytest.mark.respx2(base_url=base_url)
def test_output_text(client: OpenAI, respx2_mock: MockRouter) -> None:
    response = make_snapshot_request(
        lambda c: c.responses.create(
            model="gpt-4o-mini",
            input="What's the weather like in SF?",
        ),
        content_snapshot=snapshot(
            '{"id": "resp_689a0b2545288193953c892439b42e2800b2e36c65a1fd4b", "object": "response", "created_at": 1754925861, "status": "completed", "background": false, "error": null, "incomplete_details": null, "instructions": null, "max_output_tokens": null, "max_tool_calls": null, "model": "gpt-4o-mini-2024-07-18", "output": [{"id": "msg_689a0b2637b08193ac478e568f49e3f900b2e36c65a1fd4b", "type": "message", "status": "completed", "content": [{"type": "output_text", "annotations": [], "logprobs": [], "text": "I can\'t provide real-time updates, but you can easily check the current weather in San Francisco using a weather website or app. Typically, San Francisco has cool, foggy summers and mild winters, so it\'s good to be prepared for variable weather!"}], "role": "assistant"}], "parallel_tool_calls": true, "previous_response_id": null, "prompt_cache_key": null, "reasoning": {"effort": null, "summary": null}, "safety_identifier": null, "service_tier": "default", "store": true, "temperature": 1.0, "text": {"format": {"type": "text"}, "verbosity": "medium"}, "tool_choice": "auto", "tools": [], "top_logprobs": 0, "top_p": 1.0, "truncation": "disabled", "usage": {"input_tokens": 14, "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0}, "output_tokens": 50, "output_tokens_details": {"reasoning_tokens": 0}, "total_tokens": 64}, "user": null, "metadata": {}}'
        ),
        path="/responses",
        mock_client=client,
        respx2_mock=respx2_mock,
    )

    assert response.output_text == snapshot(
        "I can't provide real-time updates, but you can easily check the current weather in San Francisco using a weather website or app. Typically, San Francisco has cool, foggy summers and mild winters, so it's good to be prepared for variable weather!"
    )


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)  # default loose validation
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
@pytest.mark.parametrize(
    "text_fields,expected",
    [
        pytest.param([{"text": "hello"}, {"text": None}, {"text": " world"}], "hello world", id="mixed-null"),
        pytest.param([{"text": None}, {"text": None}], "", id="all-null"),
        pytest.param([{}, {"text": "hello"}], "hello", id="missing"),
        pytest.param([{"text": "hello"}, {"text": " world"}], "hello world", id="strings"),
        pytest.param([{"text": ""}], "", id="empty-string"),
        pytest.param([], "", id="empty-content"),
    ],
)
async def test_output_text_with_nullable_content(
    client: OpenAI,
    async_client: AsyncOpenAI,
    respx2_mock: MockRouter,
    sync: bool,
    text_fields: list[dict[str, str | None]],
    expected: str,
) -> None:
    content: list[dict[str, object]] = [{"type": "output_text", "annotations": [], **fields} for fields in text_fields]
    output: list[dict[str, object]] = [{"type": "message", "role": "assistant", "content": content}]
    respx2_mock.post("/responses").respond(json={"output": output})

    if sync:
        response = client.responses.create(model="gpt-4o-mini", input="Say hello")
    else:
        response = await async_client.responses.create(model="gpt-4o-mini", input="Say hello")

    assert response.to_dict()["output"] == output
    assert response.output_text == expected
    assert response.to_dict()["output"] == output


def test_completed_event_validates_the_nested_response_once() -> None:
    conversions = 0

    class Timestamp:
        def __float__(self) -> float:
            nonlocal conversions
            conversions += 1
            return 10.0

    event = construct_type(
        type_=ResponseStreamEvent,
        value={
            "type": "response.completed",
            "sequence_number": "2",
            "response": {
                "id": "resp_test",
                "created_at": Timestamp(),
                "object": "response",
                "model": "test",
                "output": [],
                "tools": [],
                "parallel_tool_calls": True,
                "tool_choice": "auto",
            },
        },
    )
    assert conversions == 1
    assert isinstance(event, ResponseCompletedEvent)
    assert event.sequence_number == 2
    assert event.response.created_at == 10.0


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False])
async def test_stream_validates_known_tags_and_preserves_incomplete_events(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_schema_scan(**_kwargs: object) -> None:
        pytest.fail("Known tags should not need schemas for unrelated event types")

    monkeypatch.setattr("openai._models._build_discriminated_union_meta", unexpected_schema_scan)
    delta = {
        "type": "response.output_text.delta",
        "delta": "hi",
        "content_index": 0,
        "output_index": 0,
        "item_id": "msg_test",
        "sequence_number": "1",
        "future_field": True,
    }
    created = {
        "type": "response.created",
        "sequence_number": "0",
        "response": {
            "id": "resp_test",
            "object": "response",
            "created_at": 0,
            "model": "test",
            "output": [],
            "tools": [],
            "parallel_tool_calls": True,
            "tool_choice": "auto",
        },
    }
    payloads = [created, {**delta, "logprobs": []}, delta, {**created, "response": {"id": "resp_test"}}]
    wire = "".join(f"data: {json.dumps(event)}\n\n" for event in payloads)
    respx2_mock.post("/responses").respond(content=wire, headers={"content-type": "text/event-stream"})
    if sync:
        events = list(client.responses.create(model="test", input="hi", stream=True))
    else:
        events = [event async for event in await async_client.responses.create(model="test", input="hi", stream=True)]

    initial, valid, incomplete, partial = events
    assert isinstance(initial, ResponseCreatedEvent)
    assert initial.sequence_number == 0
    assert initial.response.id == "resp_test"
    assert isinstance(valid, ResponseTextDeltaEvent)
    assert valid.sequence_number == 1
    assert valid.to_dict()["future_field"] is True
    assert isinstance(incomplete, ResponseTextDeltaEvent)
    assert incomplete.sequence_number == delta["sequence_number"]
    assert "logprobs" not in incomplete.model_fields_set
    assert isinstance(partial, ResponseCreatedEvent)
    assert partial.response.id == "resp_test"
    assert partial.response.model_fields_set == {"id"}


@pytest.mark.parametrize(
    "item",
    [
        {
            "id": "prog_123",
            "call_id": "call_123",
            "code": "return 42",
            "fingerprint": "fp_123",
            "type": "program",
        },
        {
            "id": "prog_out_123",
            "call_id": "call_123",
            "result": "42",
            "status": "completed",
            "type": "program_output",
        },
    ],
)
def test_parse_response_preserves_program_items(item: dict[str, object]) -> None:
    response = construct_type_unchecked(type_=Response, value={"output": [item]})

    parsed = parse_response(text_format=omit, input_tools=omit, response=response)

    assert parsed.output[0].to_dict() == item


@pytest.mark.skipif(PYDANTIC_V1, reason="Pydantic v2 tagged union schema")
@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client", [False], indirect=True)
def test_parse_list_of_discriminated_models(client: OpenAI, respx2_mock: MockRouter) -> None:
    class Text(BaseModel):
        kind: Literal["text"]
        value: str

    class Question(BaseModel):
        kind: Literal["question"]
        value: str

    class Report(BaseModel):
        steps: list[Annotated[Text | Question, Field(discriminator="kind")]]

    text = '{"steps":[{"kind":"text","value":"A"},{"kind":"question","value":"B?"}]}'
    route = respx2_mock.post("/responses").respond(
        json={"output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}]}
    )
    result = client.responses.parse(model="test", input="test", text_format=Report)
    schema = json.loads(route.calls.last.request.content)["text"]["format"]["schema"]
    items = schema["properties"]["steps"]["items"]
    # Early Pydantic v2 releases omit the type on singleton literals.
    typed_tag = Text.model_json_schema()["properties"]["kind"].get("type") == "string"
    keyword = "anyOf" if typed_tag else "oneOf"
    assert items.keys() & {"anyOf", "oneOf"} == {keyword}
    assert items[keyword] == [{"$ref": "#/$defs/Text"}, {"$ref": "#/$defs/Question"}]
    assert items["discriminator"]["propertyName"] == "kind"
    assert result.output_parsed == Report(steps=[Text(kind="text", value="A"), Question(kind="question", value="B?")])


@pytest.mark.skipif(PYDANTIC_V1, reason="Pydantic v2 field schema overrides")
@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client", [False], indirect=True)
@pytest.mark.parametrize("via_all_of", [False, True])
def test_parse_preserves_overlapping_union(client: OpenAI, respx2_mock: MockRouter, via_all_of: bool) -> None:
    class First(BaseModel):
        kind: Literal["first"]

    class Second(BaseModel):
        kind: Literal["second"] = Field(
            json_schema_extra={"allOf": [{"const": "first"}]} if via_all_of else {"const": "first"}
        )

    # Nested precedes Second in $defs. Normalizing Second can still change its tag.
    class Nested(BaseModel):
        choice: First | Second = Field(discriminator="kind")

    class Report(BaseModel):
        item: Nested

    route = respx2_mock.post("/responses").respond(json={"output": []})
    client.responses.parse(model="test", input="test", text_format=Report)
    defs = json.loads(route.calls.last.request.content)["text"]["format"]["schema"]["$defs"]
    assert defs["Second"]["properties"]["kind"]["const"] == "first"
    assert "oneOf" in defs["Nested"]["properties"]["choice"]
    assert "anyOf" not in defs["Nested"]["properties"]["choice"]


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
async def test_responses_helpers_forward_image_options(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool
) -> None:
    image: response_create_params.Image = {"context_compression": "disabled"}
    route = respx2_mock.post("/responses").respond(json={"output": []})

    if sync:
        client.responses.parse(model="test-model", input="test", image=image)
    else:
        await async_client.responses.parse(model="test-model", input="test", image=image)

    route.respond(content="data: [DONE]\n\n", headers={"content-type": "text/event-stream"})
    if sync:
        with client.responses.stream(model="test-model", input="test", image=image) as stream:
            assert list(stream) == []
    else:
        async with async_client.responses.stream(model="test-model", input="test", image=image) as stream:
            assert [event async for event in stream] == []

    assert [json.loads(call.request.content)["image"] for call in route.calls] == [image, image]


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
@pytest.mark.parametrize("explicit_options", [False, True], ids=["omitted", "explicit"])
async def test_responses_helpers_forward_background_options(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool, explicit_options: bool
) -> None:
    parse_options: response_create_params.BackgroundOptions = {"completion_window": "8h", "continuation_id": "workflow"}
    stream_options: response_create_params.BackgroundOptions = {"completion_window": "soonest"}
    route = respx2_mock.post("/responses").respond(json={"status": "queued", "output": []})

    if sync:
        parsed = client.responses.parse(
            model="test-model",
            input="test",
            background=True,
            background_options=parse_options if explicit_options else omit,
        )
    else:
        parsed = await async_client.responses.parse(
            model="test-model",
            input="test",
            background=True,
            background_options=parse_options if explicit_options else omit,
        )
    assert parsed.status == "queued"

    route.respond(content="data: [DONE]\n\n", headers={"content-type": "text/event-stream"})
    if sync:
        with client.responses.stream(
            model="test-model",
            input="test",
            background=True,
            background_options=stream_options if explicit_options else omit,
        ) as stream:
            assert list(stream) == []
    else:
        async with async_client.responses.stream(
            model="test-model",
            input="test",
            background=True,
            background_options=stream_options if explicit_options else omit,
        ) as stream:
            assert [event async for event in stream] == []

    parse_request, stream_request = [json.loads(call.request.content) for call in route.calls]
    assert stream_request["stream"] is True
    if explicit_options:
        assert parse_request["background_options"] == parse_options
        assert stream_request["background_options"] == stream_options
    else:
        assert "background_options" not in parse_request
        assert "background_options" not in stream_request


@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
def test_stream_method_definition_in_sync(sync: bool, client: OpenAI, async_client: AsyncOpenAI) -> None:
    checking_client: OpenAI | AsyncOpenAI = client if sync else async_client

    assert_signatures_in_sync(
        checking_client.responses.create,
        checking_client.responses.stream,
        exclude_params={"stream", "tools"},
    )


@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
def test_parse_method_in_sync(sync: bool, client: OpenAI, async_client: AsyncOpenAI) -> None:
    checking_client: OpenAI | AsyncOpenAI = client if sync else async_client

    assert_signatures_in_sync(
        checking_client.responses.create,
        checking_client.responses.parse,
        exclude_params={"stream", "tools"},
    )


@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
def test_parse_method_definition_in_sync(sync: bool, client: OpenAI, async_client: AsyncOpenAI) -> None:
    checking_client: OpenAI | AsyncOpenAI = client if sync else async_client

    assert_signatures_in_sync(
        checking_client.responses.create,
        checking_client.responses.parse,
        exclude_params={"tools"},
    )


def test_parse_response_with_null_output() -> None:
    response = construct_type_unchecked(type_=Response, value={"output": None})

    parsed = parse_response(text_format=omit, input_tools=omit, response=response)

    assert parsed.output == []


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
async def test_empty_initial_output_keeps_lifecycle_metadata(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    response = {"id": "resp_test", "output": [], "metadata": {"stage": "start"}}
    events = [
        {"type": "response.created", "sequence_number": 0, "response": response},
        {"type": "response.completed", "sequence_number": 1, "response": {**response, "metadata": {"stage": "end"}}},
    ]
    wire = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
    respx2_mock.post("/responses").respond(content=wire, headers={"content-type": "text/event-stream"})

    def unexpected_dump(_self: Response) -> None:
        pytest.fail("The helper serialized the initial response metadata")

    if sync:
        with client.responses.stream(model="test-model", input="test") as stream:
            with monkeypatch.context() as patch:
                patch.setattr(Response, "to_dict", unexpected_dump)
                created = next(stream)
            final = stream.get_final_response()
    else:
        async with async_client.responses.stream(model="test-model", input="test") as async_stream:
            with monkeypatch.context() as patch:
                patch.setattr(Response, "to_dict", unexpected_dump)
                created = await anext(async_stream)
            final = await async_stream.get_final_response()

    assert isinstance(created, ResponseCreatedEvent)
    assert created.response.metadata == {"stage": "start"}
    assert final.metadata == {"stage": "end"}
    state: ResponseStreamState[object] = ResponseStreamState(text_format=omit, input_tools=[])
    assert state.accumulate_event(created).metadata == {"stage": "start"}


@pytest.mark.filterwarnings("ignore:Pydantic serializer warnings:UserWarning")
def test_initial_snapshot_does_not_share_a_mutable_response_id() -> None:
    state: ResponseStreamState[object] = ResponseStreamState(text_format=omit, input_tools=[])
    state._output_only = True
    created = construct_type_unchecked(
        type_=ResponseCreatedEvent,
        value={"type": "response.created", "sequence_number": 0, "response": {"id": ["test"], "output": []}},
    )
    initial = state.accumulate_event(created)
    assert initial.id == created.response.id
    assert initial.id is not created.response.id


def test_stream_state_ignores_output_item_added_with_null_item() -> None:
    state: ResponseStreamState[object] = ResponseStreamState(text_format=omit, input_tools=[])

    created = construct_type_unchecked(
        type_=ResponseCreatedEvent,
        value={
            "type": "response.created",
            "sequence_number": 0,
            "response": {
                "id": "resp_123",
                "object": "response",
                "created_at": 0,
                "status": "in_progress",
                "background": False,
                "error": None,
                "incomplete_details": None,
                "instructions": None,
                "max_output_tokens": None,
                "max_tool_calls": None,
                "model": "gpt-4o-mini",
                "output": [],
                "parallel_tool_calls": True,
                "previous_response_id": None,
                "prompt_cache_key": None,
                "reasoning": {"effort": None, "summary": None},
                "safety_identifier": None,
                "service_tier": "default",
                "store": True,
                "temperature": 1.0,
                "text": {"format": {"type": "text"}, "verbosity": "medium"},
                "tool_choice": "auto",
                "tools": [],
                "top_logprobs": 0,
                "top_p": 1.0,
                "truncation": "disabled",
                "usage": None,
                "user": None,
                "metadata": {},
            },
        },
    )
    state.handle_event(created)

    added = construct_type_unchecked(
        type_=ResponseOutputItemAddedEvent,
        value={
            "type": "response.output_item.added",
            "sequence_number": 1,
            "output_index": 0,
            "item": None,
        },
    )

    events = state.handle_event(added)

    assert events == []
    assert state.accumulate_event(added).output == []


class Location(BaseModel):
    city: str


def _background_response(*output: dict[str, object], status: str = "completed") -> dict[str, object]:
    return {
        "id": "resp_123",
        "object": "response",
        "created_at": 0,
        "status": status,
        "background": True,
        "incomplete_details": {"reason": "max_output_tokens"} if status == "incomplete" else None,
        "model": "gpt-4o-mini",
        "output": list(output),
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
    }


def _message(text: str, *, status: str = "completed") -> dict[str, object]:
    content = {"type": "output_text", "annotations": [], "text": text}
    return {"id": "msg_123", "type": "message", "role": "assistant", "status": status, "content": [content]}


def _function_call(arguments: str, *, status: str = "completed") -> dict[str, object]:
    return {
        "id": "fc_123",
        "type": "function_call",
        "call_id": "call_123",
        "name": "get_weather",
        "status": status,
        "arguments": arguments,
    }


def _weather_tool() -> FunctionToolParam:
    return {"type": "function", "name": "get_weather", "parameters": model_json_schema(Location), "strict": True}


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
async def test_retrieve_parsed(client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool) -> None:
    route = respx2_mock.get("/responses/resp_123").respond(
        json=_background_response(_message('{"city": "Paris"}'), _function_call('{"city": "Oslo"}'))
    )

    if sync:
        response = retrieve_parsed(client.responses, "resp_123", text_format=Location, tools=[_weather_tool()])
    else:
        response = await async_retrieve_parsed(
            async_client.responses, "resp_123", text_format=Location, tools=[_weather_tool()]
        )

    assert isinstance(response, ParsedResponse)
    assert response.output_parsed == Location(city="Paris")
    function_call = response.output[1]
    assert function_call.type == "function_call"
    assert function_call.parsed_arguments == {"city": "Oslo"}
    # the parsing options are local and must not reach the API
    assert route.calls.last.request.url.query == b""
    assert route.calls.last.request.content == b""


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
@pytest.mark.parametrize("status", ["in_progress", "incomplete"])
async def test_retrieve_parsed_leaves_unfinished_items_unparsed(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool, status: str
) -> None:
    respx2_mock.get("/responses/resp_123").respond(
        json=_background_response(
            _message('{"city": "Paris"}'),
            _message('{"city": "Os', status=status),
            _function_call('{"city": "Os', status=status),
            status=status,
        )
    )

    if sync:
        response = retrieve_parsed(client.responses, "resp_123", text_format=Location, tools=[_weather_tool()])
    else:
        response = await async_retrieve_parsed(
            async_client.responses, "resp_123", text_format=Location, tools=[_weather_tool()]
        )

    assert response.status == status
    if status == "incomplete":
        assert response.incomplete_details is not None
        assert response.incomplete_details.reason == "max_output_tokens"

    # completed siblings are still parsed
    assert response.output_parsed == Location(city="Paris")
    message, function_call = response.output[1:]
    assert message.type == "message"
    assert message.content[0].type == "output_text"
    assert message.content[0].text == '{"city": "Os'
    assert message.content[0].parsed is None
    assert function_call.type == "function_call"
    assert function_call.arguments == '{"city": "Os'
    assert function_call.parsed_arguments is None


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
async def test_retrieve_parsed_validates_completed_output(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool
) -> None:
    respx2_mock.get("/responses/resp_123").respond(json=_background_response(_message('{"city": "Os')))

    with pytest.raises(ValidationError):
        if sync:
            retrieve_parsed(client.responses, "resp_123", text_format=Location)
        else:
            await async_retrieve_parsed(async_client.responses, "resp_123", text_format=Location)


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
async def test_retrieve_parsed_forwards_retrieve_params(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool
) -> None:
    route = respx2_mock.get("/responses/resp_123").respond(json=_background_response())

    if sync:
        retrieve_parsed(client.responses, "resp_123", include=["reasoning.encrypted_content"])
    else:
        await async_retrieve_parsed(async_client.responses, "resp_123", include=["reasoning.encrypted_content"])

    assert dict(route.calls.last.request.url.params) == {"include[]": "reasoning.encrypted_content"}


@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
async def test_retrieve_parsed_rejects_empty_response_id(client: OpenAI, async_client: AsyncOpenAI, sync: bool) -> None:
    with pytest.raises(ValueError, match="Expected a non-empty value for `response_id`"):
        if sync:
            retrieve_parsed(client.responses, "")
        else:
            await async_retrieve_parsed(async_client.responses, "")
