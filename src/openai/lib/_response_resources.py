from __future__ import annotations

from copy import copy
from typing import TYPE_CHECKING, Any, List, Type, Callable, Iterable, cast
from functools import partial

import httpx2
from pydantic import BaseModel

from openai._types import NOT_GIVEN, Body, Omit, Query, Headers, NotGiven, omit
from openai._utils import (
    is_dict,
    is_list,
    is_given,
    is_tuple,
    is_mapping,
    is_iterable,
    path_template,
    maybe_transform,
    strip_not_given,
    async_maybe_transform,
)
from openai._compat import model_dump
from openai._streaming import Stream
from openai.lib._tools import PydanticFunctionTool, ResponsesPydanticFunctionTool
from openai._base_client import make_request_options
from openai.types.responses import response_create_params, response_retrieve_params
from openai.lib._parsing._responses import (
    TextFormatT,
    parse_response,
    type_to_text_format_param as _type_to_text_format_param,
)
from openai.types.responses.response import Response
from openai.types.responses.tool_param import ToolParam, ParseableToolParam
from openai.types.responses.parsed_response import ParsedResponse
from openai.lib.streaming.responses._responses import ResponseStreamManager, AsyncResponseStreamManager
from openai.types.responses.response_stream_event import ResponseStreamEvent
from openai.types.responses.response_text_config_param import ResponseTextConfigParam

if TYPE_CHECKING:
    from openai.resources.responses.responses import Responses, AsyncResponses


def _output_text_parser(
    *,
    input: object,
    text: ResponseTextConfigParam | Omit,
    text_format: type[TextFormatT] | Omit,
    parse_as: type[TextFormatT] | None | Omit,
    streaming: bool,
) -> type[TextFormatT] | Omit:
    if parse_as is None:
        return omit

    if is_list(input):
        for item in reversed(input):
            if not is_dict(item) or item.get("type") != "configuration_update":
                continue
            update = item.get("text")
            if not is_dict(update) or not is_dict(fmt := update.get("format")):
                continue
            if fmt.get("type") == "text":
                if is_given(parse_as):
                    raise TypeError("Cannot use parse_as with a plain-text format update")
                return omit
            if is_given(text_format) and not is_given(parse_as) and (not is_given(text) or fmt != text.get("format")):
                if streaming:
                    # Streams have no parse_as override for a replacement schema.
                    return omit
                raise TypeError(
                    "Pass parse_as for the updated output schema, or parse_as=None to read plain output_text"
                )
            break

    return parse_as if is_given(parse_as) else text_format


def _model_json(value: object) -> object:
    # Match the JSON encoder for Pydantic models while retaining mapping-based tool helpers.
    if isinstance(value, BaseModel):
        return model_dump(value, exclude_unset=True, mode="json", by_alias=True)
    return value


def _tool_entries(value: object, *, allow_iterable: bool = False) -> list[object] | None:
    # Inspect the wire shape first. History entries can also contain one-shot iterables.
    value = _model_json(value)
    if (
        is_list(value)
        or is_tuple(value)
        or (allow_iterable and is_iterable(value) and not isinstance(value, (str, bytes)) and not is_mapping(value))
    ):
        return [_model_json(entry) for entry in value]
    return None


def _snapshot_updates(params: dict[str, Any]) -> list[tuple[str, list[object]]]:
    history = params.get("input")
    if not (is_list(history) or is_tuple(history)):
        return []

    updates: list[tuple[str, list[object]]] = []
    snapshot: list[object] | None = None
    for index, item in enumerate(history):
        if isinstance(item, BaseModel) and getattr(item, "type", None) in ("configuration_update", "additional_tools"):
            item = _model_json(item)
        if not is_mapping(item) or item.get("type") not in ("configuration_update", "additional_tools"):
            continue
        if snapshot is None:
            snapshot = list(history)
            params["input"] = snapshot
        if item["type"] == "configuration_update":
            # A dictionary can reuse just the text setting or format from a compacted model.
            text = _model_json(item.get("text"))
            if is_mapping(text) and "format" in text:
                item = {**item, "text": {**text, "format": _model_json(text["format"])}}
        snapshot[index] = item
        if item["type"] == "additional_tools":
            # These declarations are bare tools. Keep their parser wrappers and share the list with the request.
            if item.get("role") == "developer":
                entries = _tool_entries(item.get("tools"), allow_iterable=True)
                if entries is not None:
                    snapshot[index] = {**item, "tools": entries}
                    updates.append(("additional_tools", entries))
            continue
        update = _model_json(item.get("tools"))
        if not is_mapping(update):
            continue
        changes = dict(update)
        snapshot[index] = {**item, "tools": changes}
        for operation in ("remove", "add", "replace"):
            entries = _tool_entries(update.get(operation), allow_iterable=True)
            if entries is None:
                continue
            changes[operation] = entries
            updates.append((operation, entries))
    return updates


def _response_parsers(
    tools: list[ToolParam] | Omit,
    params: dict[str, Any],
    extra_body: Body | None,
    *,
    text: ResponseTextConfigParam | Omit,
    text_format: type[TextFormatT] | Omit,
    parse_as: type[TextFormatT] | None | Omit = omit,
    streaming: bool = False,
) -> tuple[list[ToolParam] | Omit, type[TextFormatT] | Omit, Body | None]:
    """Select both parsers from the effective history without changing the initial request schemas."""
    if is_mapping(extra_body):
        # As in FinalRequestOptions, NOT_GIVEN leaves a keyword intact and omit deletes it.
        extra_body = strip_not_given(extra_body)
        # An explicit tools override replaces the entire keyword list, including its Pydantic parsers.
        if "tools" in extra_body:
            override = _tool_entries(extra_body["tools"])
            tools = omit
            if override is not None:
                extra_body["tools"] = override
                tools = []
                for index, tool in enumerate(override):
                    if not is_mapping(tool) or "type" not in tool:
                        continue
                    if tool["type"] == "namespace" and (members := _tool_entries(tool.get("tools"))) is not None:
                        tool = {**tool, "tools": members}
                        override[index] = tool
                    tools.append(cast(ToolParam, tool))
        if "input" in extra_body:
            params = extra_body
            if (history := _tool_entries(params["input"])) is not None:
                params["input"] = history
    updates = _snapshot_updates(params)
    output_format = _output_text_parser(
        input=params.get("input"), text=text, text_format=text_format, parse_as=parse_as, streaming=streaming
    )
    return _parser_tools(tools, updates), output_format, extra_body


def _parser_tools(tools: list[ToolParam] | Omit, updates: list[tuple[str, list[object]]]) -> list[ToolParam] | Omit:
    if not updates:
        return tools

    # Keep disabled definitions for later references, including their Pydantic wrappers.
    known: dict[tuple[str, str], ToolParam] = {}
    if is_given(tools):
        for tool in tools:
            if tool["type"] in ("function", "namespace") and isinstance(name := tool.get("name"), str):
                known[tool["type"], name] = tool
    active = known.copy()
    # Keep only the last change per member. A whole-namespace update resets that selection.
    member_changes: dict[tuple[str, str], dict[str, bool]] = {}
    for operation, entries in updates:
        if operation == "replace":
            active.clear()
            member_changes.clear()
        remove = operation == "remove"
        declaration = operation == "additional_tools"
        for position, entry in enumerate(entries):
            if not is_mapping(entry):
                continue
            target = entry
            if not remove and not declaration:
                field = "definition" if "definition" in entry else "reference"
                nested = entry.get(field)
                target = _model_json(nested)
                if target is not nested:
                    # A second model dump can exhaust one-shot fields such as allowed_callers.
                    entries[position] = {**entry, field: target}
            if not is_mapping(target):
                continue
            kind, name = target.get("type"), target.get("name")
            if not isinstance(kind, str) or kind not in ("function", "namespace") or not isinstance(name, str):
                continue
            namespace = target.get("namespace")
            if kind == "function" and isinstance(namespace, str):
                key = ("namespace", namespace)
                if key in known:
                    member_changes.setdefault(key, {})[name] = not remove
                continue

            key = (kind, name)
            if remove:
                active.pop(key, None)
                member_changes.pop(key, None)
                continue
            if declaration or "definition" in entry:
                if kind == "namespace":
                    members = _tool_entries(target.get("tools"), allow_iterable=True)
                    if members is None:
                        continue
                    target = {**target, "tools": members}
                    entries[position] = target if declaration else {**entry, "definition": target}
                known[key] = cast(ToolParam, target)
            if key in known:
                active[key] = known[key]
                member_changes.pop(key, None)

    # Scan each affected namespace once, including references into a disabled namespace.
    for key, changes in member_changes.items():
        group = known[key]
        if group["type"] == "namespace":
            default_enabled = key in active
            selected = [
                fn
                for fn in group["tools"]
                if isinstance(fn, dict)
                and isinstance(member_name := fn.get("name"), str)
                and changes.get(member_name, default_enabled)
            ]
            active[key] = {**group, "tools": selected}
    return list(active.values())


def _parse_request_body(
    create_params: dict[str, Any],
    *,
    text: ResponseTextConfigParam | Omit,
    tools: Iterable[ToolParam] | Omit,
) -> Body:
    # Keep routing fields before request content in the serialized body.
    return maybe_transform(
        {
            "model": create_params.get("model", omit),
            "stream": create_params.get("stream", omit),
            "service_tier": create_params.get("service_tier", omit),
            **create_params,
            "text": text,
            "tools": tools,
        },
        response_create_params.ResponseCreateParams,
    )


def parse(
    resource: Responses,
    *,
    text_format: type[TextFormatT] | Omit = omit,
    parse_as: type[TextFormatT] | None | Omit = omit,
    tools: Iterable[ParseableToolParam] | Omit = omit,
    # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
    # The extra values given here take precedence over values defined on the client or passed to this method.
    extra_headers: Headers | None = None,
    extra_query: Query | None = None,
    extra_body: Body | None = None,
    timeout: float | httpx2.Timeout | None | NotGiven = NOT_GIVEN,
    **create_params: Any,
) -> ParsedResponse[TextFormatT]:
    text: ResponseTextConfigParam | Omit = create_params.get("text", omit)
    if is_given(text_format):
        if not text:
            text = {}

        if "format" in text:
            raise TypeError("Cannot mix and match text.format with text_format")
        text = copy(text)
        text["format"] = _type_to_text_format_param(text_format)

    tools = _make_tools(tools)
    parser_tools, output_format, extra_body = _response_parsers(
        tools, create_params, extra_body, text=text, text_format=text_format, parse_as=parse_as
    )

    def parser(raw_response: Response) -> ParsedResponse[TextFormatT]:
        return parse_response(
            input_tools=parser_tools,
            text_format=output_format,
            response=raw_response,
        )

    return resource._post(
        "/responses",
        body=_parse_request_body(create_params, text=text, tools=tools),
        options=make_request_options(
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            timeout=timeout,
            post_parser=parser,
            security={"bearer_auth": True},
        ),
        # we turn the `Response` instance into a `ParsedResponse`
        # in the `parser` function above
        cast_to=cast("Type[ParsedResponse[TextFormatT]]", Response),
    )


async def async_parse(
    resource: AsyncResponses,
    *,
    text_format: type[TextFormatT] | Omit = omit,
    parse_as: type[TextFormatT] | None | Omit = omit,
    tools: Iterable[ParseableToolParam] | Omit = omit,
    # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
    # The extra values given here take precedence over values defined on the client or passed to this method.
    extra_headers: Headers | None = None,
    extra_query: Query | None = None,
    extra_body: Body | None = None,
    timeout: float | httpx2.Timeout | None | NotGiven = NOT_GIVEN,
    **create_params: Any,
) -> ParsedResponse[TextFormatT]:
    text: ResponseTextConfigParam | Omit = create_params.get("text", omit)
    if is_given(text_format):
        if not text:
            text = {}

        if "format" in text:
            raise TypeError("Cannot mix and match text.format with text_format")
        text = copy(text)
        text["format"] = _type_to_text_format_param(text_format)

    tools = _make_tools(tools)
    parser_tools, output_format, extra_body = _response_parsers(
        tools, create_params, extra_body, text=text, text_format=text_format, parse_as=parse_as
    )

    def parser(raw_response: Response) -> ParsedResponse[TextFormatT]:
        return parse_response(
            input_tools=parser_tools,
            text_format=output_format,
            response=raw_response,
        )

    return await resource._post(
        "/responses",
        body=_parse_request_body(create_params, text=text, tools=tools),
        options=make_request_options(
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            timeout=timeout,
            post_parser=parser,
            security={"bearer_auth": True},
        ),
        # we turn the `Response` instance into a `ParsedResponse`
        # in the `parser` function above
        cast_to=cast("Type[ParsedResponse[TextFormatT]]", Response),
    )


def retrieve_parsed(
    resource: Responses,
    response_id: str,
    *,
    text_format: type[TextFormatT] | Omit = omit,
    tools: Iterable[ParseableToolParam] | Omit = omit,
    # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
    # The extra values given here take precedence over values defined on the client or passed to this method.
    extra_headers: Headers | None = None,
    extra_query: Query | None = None,
    extra_body: Body | None = None,
    timeout: float | httpx2.Timeout | None | NotGiven = NOT_GIVEN,
    **retrieve_params: Any,
) -> ParsedResponse[TextFormatT]:
    if not response_id:
        raise ValueError(f"Expected a non-empty value for `response_id` but received {response_id!r}")

    parser_tools = _make_tools(tools)

    def parser(raw_response: Response) -> ParsedResponse[TextFormatT]:
        return parse_response(
            input_tools=parser_tools,
            text_format=text_format,
            response=raw_response,
        )

    return resource._get(
        path_template("/responses/{response_id}", response_id=response_id),
        options=make_request_options(
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            timeout=timeout,
            query=maybe_transform(retrieve_params, response_retrieve_params.ResponseRetrieveParams),
            post_parser=parser,
            security={"bearer_auth": True},
        ),
        # we turn the `Response` instance into a `ParsedResponse`
        # in the `parser` function above
        cast_to=cast("Type[ParsedResponse[TextFormatT]]", Response),
    )


async def async_retrieve_parsed(
    resource: AsyncResponses,
    response_id: str,
    *,
    text_format: type[TextFormatT] | Omit = omit,
    tools: Iterable[ParseableToolParam] | Omit = omit,
    # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
    # The extra values given here take precedence over values defined on the client or passed to this method.
    extra_headers: Headers | None = None,
    extra_query: Query | None = None,
    extra_body: Body | None = None,
    timeout: float | httpx2.Timeout | None | NotGiven = NOT_GIVEN,
    **retrieve_params: Any,
) -> ParsedResponse[TextFormatT]:
    if not response_id:
        raise ValueError(f"Expected a non-empty value for `response_id` but received {response_id!r}")

    parser_tools = _make_tools(tools)

    def parser(raw_response: Response) -> ParsedResponse[TextFormatT]:
        return parse_response(
            input_tools=parser_tools,
            text_format=text_format,
            response=raw_response,
        )

    return await resource._get(
        path_template("/responses/{response_id}", response_id=response_id),
        options=make_request_options(
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            timeout=timeout,
            query=await async_maybe_transform(retrieve_params, response_retrieve_params.ResponseRetrieveParams),
            post_parser=parser,
            security={"bearer_auth": True},
        ),
        # we turn the `Response` instance into a `ParsedResponse`
        # in the `parser` function above
        cast_to=cast("Type[ParsedResponse[TextFormatT]]", Response),
    )


def stream(
    resource: Responses,
    *,
    response_id: str | Omit = omit,
    text_format: type[TextFormatT] | Omit = omit,
    tools: Iterable[ParseableToolParam] | Omit = omit,
    starting_after: int | Omit = omit,
    # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
    # The extra values given here take precedence over values defined on the client or passed to this method.
    extra_headers: Headers | None = None,
    extra_query: Query | None = None,
    extra_body: Body | None = None,
    timeout: float | httpx2.Timeout | None | NotGiven = NOT_GIVEN,
    **create_params: Any,
) -> ResponseStreamManager[TextFormatT]:
    new_response_args_names = [key for key, value in create_params.items() if is_given(value)]

    if (is_given(response_id) or is_given(starting_after)) and len(new_response_args_names) > 0:
        raise ValueError(
            "Cannot provide both response_id/starting_after can't be provided together with "
            + ", ".join(new_response_args_names)
        )
    tools = _make_tools(tools)
    include = create_params.get("include", omit)
    if new_response_args_names:
        input = create_params.get("input", omit)
        model = create_params.get("model", omit)
        text: ResponseTextConfigParam | Omit = create_params.get("text", omit)
        if not is_given(input):
            raise ValueError("input must be provided when creating a new response")

        if not is_given(model):
            raise ValueError("model must be provided when creating a new response")

        if is_given(text_format):
            if not text:
                text = {}

            if "format" in text:
                raise TypeError("Cannot mix and match text.format with text_format")

            text = copy(text)
            text["format"] = _type_to_text_format_param(text_format)

        create_params.pop("stream", None)
        create_params.update(text=text, tools=tools)
        parser_tools, output_format, extra_body = _response_parsers(
            tools, create_params, extra_body, text=text, text_format=text_format, streaming=True
        )
        api_request: Callable[[], Stream[ResponseStreamEvent]] = partial(
            resource.create,
            stream=True,
            **create_params,
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            timeout=timeout,
        )

        return ResponseStreamManager(
            api_request,
            text_format=output_format,
            input_tools=parser_tools,
            starting_after=None,
        )
    else:
        if not is_given(response_id):
            raise ValueError("id must be provided when streaming an existing response")

        return ResponseStreamManager(
            lambda: resource.retrieve(
                response_id=response_id,
                stream=True,
                include=include or [],
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                starting_after=omit,
                timeout=timeout,
            ),
            text_format=text_format,
            input_tools=tools,
            starting_after=starting_after if is_given(starting_after) else None,
        )


def async_stream(
    resource: AsyncResponses,
    *,
    response_id: str | Omit = omit,
    text_format: type[TextFormatT] | Omit = omit,
    tools: Iterable[ParseableToolParam] | Omit = omit,
    starting_after: int | Omit = omit,
    # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
    # The extra values given here take precedence over values defined on the client or passed to this method.
    extra_headers: Headers | None = None,
    extra_query: Query | None = None,
    extra_body: Body | None = None,
    timeout: float | httpx2.Timeout | None | NotGiven = NOT_GIVEN,
    **create_params: Any,
) -> AsyncResponseStreamManager[TextFormatT]:
    new_response_args_names = [key for key, value in create_params.items() if is_given(value)]

    if (is_given(response_id) or is_given(starting_after)) and len(new_response_args_names) > 0:
        raise ValueError(
            "Cannot provide both response_id/starting_after can't be provided together with "
            + ", ".join(new_response_args_names)
        )

    tools = _make_tools(tools)
    include = create_params.get("include", omit)
    if new_response_args_names:
        input = create_params.get("input", omit)
        model = create_params.get("model", omit)
        text: ResponseTextConfigParam | Omit = create_params.get("text", omit)
        if isinstance(input, NotGiven):
            raise ValueError("input must be provided when creating a new response")

        if not is_given(model):
            raise ValueError("model must be provided when creating a new response")

        if is_given(text_format):
            if not text:
                text = {}

            if "format" in text:
                raise TypeError("Cannot mix and match text.format with text_format")
            text = copy(text)
            text["format"] = _type_to_text_format_param(text_format)

        create_params.pop("stream", None)
        create_params.update(text=text, tools=tools)
        parser_tools, output_format, extra_body = _response_parsers(
            tools, create_params, extra_body, text=text, text_format=text_format, streaming=True
        )
        api_request = resource.create(
            stream=True,
            **create_params,
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            timeout=timeout,
        )

        return AsyncResponseStreamManager(
            api_request,
            text_format=output_format,
            input_tools=parser_tools,
            starting_after=None,
        )
    else:
        if isinstance(response_id, Omit):
            raise ValueError("response_id must be provided when streaming an existing response")

        api_request = resource.retrieve(
            response_id,
            stream=True,
            include=include or [],
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            timeout=timeout,
        )
        return AsyncResponseStreamManager(
            api_request,
            text_format=text_format,
            input_tools=tools,
            starting_after=starting_after if is_given(starting_after) else None,
        )


def _make_tools(tools: Iterable[ParseableToolParam] | Omit) -> List[ToolParam] | Omit:
    if not is_given(tools):
        return omit

    converted_tools: List[ToolParam] = []
    for tool in tools:
        if tool["type"] == "namespace":
            converted_tools.append({**tool, "tools": list(tool["tools"])})
            continue
        if tool["type"] != "function":
            converted_tools.append(tool)
            continue

        if "function" not in tool:
            # standard Responses API case
            converted_tools.append(tool)
            continue

        function = cast(Any, tool)["function"]
        if not isinstance(function, PydanticFunctionTool):
            raise Exception(
                "Expected Chat Completions function tool shape to be created using `openai.pydantic_function_tool()`"
            )

        assert "parameters" in function
        new_tool = ResponsesPydanticFunctionTool(
            {
                "type": "function",
                "name": function["name"],
                "description": function.get("description"),
                "parameters": function["parameters"],
                "strict": function.get("strict") or False,
            },
            function.model,
        )

        # Retain applicable options added to the compatibility definition.
        new_tool.update({key: value for key, value in function.items() if key not in new_tool})
        converted_tools.append(new_tool.cast())

    return converted_tools
