from __future__ import annotations

from copy import copy
from typing import TYPE_CHECKING, Any, List, Type, Callable, Iterable, cast
from functools import partial

import httpx2

from openai._types import NOT_GIVEN, Body, Omit, Query, Headers, NotGiven, omit
from openai._utils import is_dict, is_list, is_given, maybe_transform
from openai._streaming import Stream
from openai.lib._tools import PydanticFunctionTool, ResponsesPydanticFunctionTool
from openai._base_client import make_request_options
from openai.types.responses import response_create_params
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
                raise TypeError(
                    "Pass parse_as for the updated output schema, or parse_as=None to read plain output_text"
                )
            break

    return parse_as if is_given(parse_as) else text_format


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
        response_create_params.ResponseCreateParamsStreaming
        if create_params.get("stream")
        else response_create_params.ResponseCreateParamsNonStreaming,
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

    input = create_params.get("input", omit)
    output_format = _output_text_parser(
        input=extra_body.get("input", input) if is_dict(extra_body) else input,
        text=text,
        text_format=text_format,
        parse_as=parse_as,
    )
    tools = _make_tools(tools)

    def parser(raw_response: Response) -> ParsedResponse[TextFormatT]:
        return parse_response(
            input_tools=tools,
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

    input = create_params.get("input", omit)
    output_format = _output_text_parser(
        input=extra_body.get("input", input) if is_dict(extra_body) else input,
        text=text,
        text_format=text_format,
        parse_as=parse_as,
    )
    tools = _make_tools(tools)

    def parser(raw_response: Response) -> ParsedResponse[TextFormatT]:
        return parse_response(
            input_tools=tools,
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
        text = create_params.get("text", omit)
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
            text_format=text_format,
            input_tools=tools,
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
        text = create_params.get("text", omit)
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
            text_format=text_format,
            input_tools=tools,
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
