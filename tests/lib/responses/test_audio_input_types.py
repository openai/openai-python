from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.respx2 import MockRouter
from openai._compat import model_parse
from openai.types.beta import BetaResponseInputMessageItem, BetaResponseReturnedInputAudio
from openai.types.responses import ResponseInputMessageItem, ResponseReturnedInputAudio

from ...conftest import base_url

if TYPE_CHECKING:
    from openai.types.beta import (
        BetaResponseInputItemParam,
        BetaResponseInputContentParam,
        BetaResponseInputAudioURLParam,
        BetaResponseInputAudioFileParam,
        BetaResponseMediaUserMessageParam,
        BetaResponseVideoReadCallInputParam,
    )
    from openai.types.responses import (
        ClockToolParam,
        ResponseInputItemParam,
        ResponseInputContentParam,
        ResponseInputAudioURLParam,
        ResponseVideoReadToolParam,
        ResponseClockCallParamParam,
        ResponseInputAudioFileParam,
        ResponseMediaUserMessageParam,
        ResponseVideoReadCallInputParam,
        ResponseClockCallOutputParamParam,
        ResponseReasoningDeadlineParamParam,
        ResponseCurrentTimeReminderParamParam,
        ResponseConfigurationUpdateItemParamParam,
    )
    from openai.resources.responses.responses import ResponsesConnection
    from openai.resources.beta.responses.responses import ResponsesConnection as BetaResponsesConnection

    def check_conversation_items(
        client: OpenAI,
        deadline: ResponseReasoningDeadlineParamParam,
        reminder: ResponseCurrentTimeReminderParamParam,
        call: ResponseClockCallParamParam,
        result: ResponseClockCallOutputParamParam,
        update: ResponseConfigurationUpdateItemParamParam,
    ) -> None:
        client.responses.create(model="test-model", input=[deadline, reminder, call, result, update])
        client.beta.responses.create(model="test-model", input=[deadline, reminder, call, result])
        client.conversations.create(items=[{"id": "msg_1"}])
        client.conversations.items.create("conv_1", items=[{"id": "msg_1"}])

        client.conversations.create(items=[update])  # ty: ignore[invalid-argument-type]
        client.conversations.items.create("conv_1", items=[update])  # ty: ignore[invalid-argument-type]
        client.conversations.create(items=[deadline])  # ty: ignore[invalid-argument-type]
        client.conversations.create(items=[reminder])  # ty: ignore[invalid-argument-type]
        client.conversations.create(items=[call])  # ty: ignore[invalid-argument-type]
        client.conversations.create(items=[result])  # ty: ignore[invalid-argument-type]
        client.conversations.items.create("conv_1", items=[deadline])  # ty: ignore[invalid-argument-type]
        client.conversations.items.create("conv_1", items=[reminder])  # ty: ignore[invalid-argument-type]
        client.conversations.items.create("conv_1", items=[call])  # ty: ignore[invalid-argument-type]
        client.conversations.items.create("conv_1", items=[result])  # ty: ignore[invalid-argument-type]

    def check_context_input(
        client: OpenAI, read: ResponseVideoReadCallInputParam, beta_read: BetaResponseVideoReadCallInputParam
    ) -> None:
        beta_reference: BetaResponseMediaUserMessageParam = {
            "role": "user",
            "content": [{"type": "input_video_reference", "execution": "client", "video_id": "clip"}],
        }
        reference: ResponseMediaUserMessageParam = {
            "role": "user",
            "content": [{"type": "input_video_reference", "execution": "client", "video_id": "clip"}],
        }
        video: ResponseVideoReadToolParam = {"type": "video_read", "execution": "client"}
        client.responses.create(model="test-model", input=[reference, read], tools=[video])
        client.beta.responses.create(model="test-model", input=[beta_reference, beta_read], tools=[video])
        client.responses.compact(model="test-model", input=[reference, read], tools=[video])
        client.beta.responses.compact(model="test-model", input=[beta_reference, beta_read], tools=[video])
        client.responses.input_tokens.count(input=[reference])  # ty: ignore[invalid-argument-type]
        client.beta.responses.input_tokens.count(input=[beta_reference])  # ty: ignore[invalid-argument-type]
        client.responses.input_tokens.count(input=[read])  # ty: ignore[invalid-argument-type]
        client.beta.responses.input_tokens.count(input=[beta_read])  # ty: ignore[invalid-argument-type]

    def check_tool_scope(client: OpenAI, clock: ClockToolParam, video: ResponseVideoReadToolParam) -> None:
        client.responses.create(model="test-model", tools=[clock, video])
        client.beta.responses.create(model="test-model", tools=[clock, video])
        client.responses.compact(model="test-model", input="hi", tools=[clock])
        client.beta.responses.compact(model="test-model", input="hi", tools=[clock])
        client.responses.compact(model="test-model", input="hi", tools=[video])
        client.beta.responses.compact(model="test-model", input="hi", tools=[video])
        client.responses.create(
            model="test-model",
            input=[{"type": "additional_tools", "role": "developer", "tools": [clock]}],  # ty: ignore[invalid-argument-type]
        )
        client.responses.create(
            model="test-model",
            input=[{"type": "additional_tools", "role": "developer", "tools": [video]}],  # ty: ignore[invalid-argument-type]
        )
        client.responses.create(
            model="test-model",
            input=[{"type": "tool_search_output", "execution": "server", "tools": [clock]}],  # ty: ignore[invalid-argument-type]
        )
        client.responses.create(
            model="test-model",
            input=[{"type": "tool_search_output", "execution": "server", "tools": [video]}],  # ty: ignore[invalid-argument-type]
        )

    def check_existing_content(
        client: OpenAI, part: ResponseInputContentParam, beta_part: BetaResponseInputContentParam
    ) -> None:
        client.responses.create(model="test-model", input=[{"role": "user", "content": [part]}])
        client.beta.responses.create(model="test-model", input=[{"role": "user", "content": [beta_part]}])

    def check_audio(client: OpenAI) -> None:
        # Check the public overloads, including the ordinary-message branch.
        client.responses.create(
            model="test-model",
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_audio", "audio_url": "data:audio/wav;base64,AQID"},
                        {"type": "input_audio", "file_id": "file-test"},
                    ],
                }
            ],
        )
        client.beta.responses.create(
            model="test-model",
            input=[{"role": "user", "content": [{"type": "input_audio", "file_id": "file-test"}]}],
        )
        client.responses.create(
            model="test-model",
            input=[{"role": "user", "content": [{"type": "input_audio"}]}],  # ty: ignore[invalid-argument-type]
        )
        client.responses.create(
            model="test-model",
            input=[{"role": "developer", "content": [{"type": "input_audio", "file_id": "file-test"}]}],  # ty: ignore[invalid-argument-type]
        )
        client.responses.create(
            model="test-model",
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_audio", "file_id": "file-test", "audio_url": "data:audio/wav;base64,AQID"}
                    ],
                }
            ],  # ty: ignore[invalid-argument-type]
        )
        client.beta.responses.create(
            model="test-model",
            input=[{"role": "user", "content": [{"type": "input_audio"}]}],  # ty: ignore[invalid-argument-type]
        )
        client.beta.responses.create(
            model="test-model",
            input=[{"role": "system", "content": [{"type": "input_audio", "file_id": "file-test"}]}],  # ty: ignore[invalid-argument-type]
        )
        client.beta.responses.create(
            model="test-model",
            input=[
                {
                    "role": "user",
                    "content": [
                        {"type": "input_audio", "file_id": "file-test", "audio_url": "data:audio/wav;base64,AQID"}
                    ],
                }
            ],  # ty: ignore[invalid-argument-type]
        )

    def check_tool_audio(
        client: OpenAI,
        file: ResponseInputAudioFileParam,
        url: ResponseInputAudioURLParam,
        beta_file: BetaResponseInputAudioFileParam,
        beta_url: BetaResponseInputAudioURLParam,
    ) -> None:
        client.responses.input_tokens.count(
            input=[
                {"type": "function_call_output", "call_id": "call_1", "output": [url]},
                {
                    "type": "custom_tool_call_output",
                    "call_id": "call_2",
                    "output": [file, {"type": "input_image", "file_id": "file-image"}],
                },
            ],
        )
        client.beta.responses.input_tokens.count(
            input=[
                {"type": "function_call_output", "call_id": "call_1", "output": [beta_url]},
                {
                    "type": "custom_tool_call_output",
                    "call_id": "call_2",
                    "output": [beta_file, {"type": "input_image", "file_id": "file-image"}],
                },
            ],
        )
        client.responses.create(
            model="test-model",
            input=[
                {"type": "function_call_output", "call_id": "call_1", "output": [file, url]},
                {
                    "type": "custom_tool_call_output",
                    "call_id": "call_2",
                    "status": None,
                    "output": [
                        file,
                        {"type": "input_image", "file_id": "file-image"},
                        {"type": "input_text", "text": "label", "prompt_cache_breakpoint": None},
                        url,
                    ],
                },
            ],
        )
        client.beta.responses.create(
            model="test-model",
            input=[
                {"type": "function_call_output", "call_id": "call_1", "output": [beta_file, beta_url]},
                {
                    "type": "custom_tool_call_output",
                    "call_id": "call_2",
                    "status": None,
                    "output": [beta_file, {"type": "input_image", "file_id": "file-image"}, beta_url],
                },
            ],
        )
        client.responses.create(
            model="test-model",
            input=[{"type": "function_call_output", "call_id": "call", "output": [{"type": "input_audio"}]}],  # ty: ignore[invalid-argument-type]
        )
        client.beta.responses.create(
            model="test-model",
            input=[
                {
                    "type": "custom_tool_call_output",
                    "call_id": "call",
                    "output": [
                        {"type": "input_audio", "file_id": "file-test", "audio_url": "data:audio/wav;base64,AQID"}
                    ],
                }
            ],  # ty: ignore[invalid-argument-type]
        )
        client.responses.create(
            model="test-model",
            input=[
                {
                    "type": "custom_tool_call_output",
                    "call_id": "call",
                    "output": [{"type": "input_audio", "file_id": "file-test", "format": {"type": "audio/pcm"}}],
                }
            ],  # ty: ignore[invalid-argument-type]
        )

    def check_socket_audio(socket: ResponsesConnection, beta: BetaResponsesConnection) -> None:
        socket.send(
            {
                "type": "response.create",
                "input": [{"role": "user", "content": [{"type": "input_audio", "file_id": "file-test"}]}],
            }
        )
        beta.send(
            {
                "type": "response.create",
                "input": [
                    {"role": "user", "content": [{"type": "input_audio", "audio_url": "data:audio/wav;base64,AQID"}]}
                ],
            }
        )
        socket.send({"type": "response.create", "input": [{"role": "user", "content": [{"type": "input_audio"}]}]})  # ty: ignore[invalid-argument-type]
        beta.send(
            {  # ty: ignore[invalid-argument-type]
                "type": "response.create",
                "input": [{"role": "system", "content": [{"type": "input_audio", "file_id": "file-test"}]}],
            }
        )


def test_returned_audio_can_omit_the_source() -> None:
    item = {"type": "message", "id": "msg_test", "role": "user", "content": [{"type": "input_audio"}]}
    assert isinstance(model_parse(ResponseInputMessageItem, item).content[0], ResponseReturnedInputAudio)
    assert isinstance(model_parse(BetaResponseInputMessageItem, item).content[0], BetaResponseReturnedInputAudio)


@pytest.mark.respx2(base_url=base_url)
@pytest.mark.parametrize("client,async_client", [(False, False)], indirect=True)
@pytest.mark.parametrize("sync", [True, False], ids=["sync", "async"])
@pytest.mark.parametrize("beta", [False, True], ids=["stable", "beta"])
async def test_compact_accepts_input_iterator(
    client: OpenAI, async_client: AsyncOpenAI, respx2_mock: MockRouter, sync: bool, beta: bool
) -> None:
    route = respx2_mock.post("/responses/compact").respond(json={"object": "response.compaction", "output": []})
    if beta:
        beta_item: BetaResponseInputItemParam = {"role": "user", "content": "hi"}
        if sync:
            client.beta.responses.compact(model="test-model", input=iter([beta_item]))
        else:
            await async_client.beta.responses.compact(model="test-model", input=iter([beta_item]))
    else:
        item: ResponseInputItemParam = {"role": "user", "content": "hi"}
        if sync:
            client.responses.compact(model="test-model", input=iter([item]))
        else:
            await async_client.responses.compact(model="test-model", input=iter([item]))
    assert json.loads(route.calls.last.request.content)["input"] == [{"role": "user", "content": "hi"}]
