import json
import inspect
import tempfile
import threading
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import anyio
import pytest

from openai import OpenAIError
from openai.resources.responses import responses
from openai.resources.beta.responses import responses as beta_responses

APPEND = {"type": "content_part_buffer.append", "buffer_id": "old-buffer", "data": "AA=="}
USE_BUFFER = {
    "type": "response.create",
    "input": [{"role": "user", "content": [{"type": "content_part_buffer_reference", "buffer_id": "old-buffer"}]}],
}
TEXT = {"type": "response.create", "input": "text queued during reconnect"}


@pytest.mark.parametrize("api", [responses, beta_responses])
@pytest.mark.parametrize("is_async", [False, True])
async def test_append_encodes_binary_file_wrappers(api, is_async):
    mock = AsyncMock if is_async else MagicMock
    socket = MagicMock(send=mock(), close=mock())
    connection_type = api.AsyncResponsesConnection if is_async else api.ResponsesConnection
    connection = connection_type(socket, make_ws=mock(), on_reconnecting=lambda _: None, initial_delay=0)
    caller = threading.get_ident()
    with tempfile.NamedTemporaryFile() as chunk:
        chunk.write(b"abc")
        chunk.seek(0)
        read = chunk.read

        def read_chunk():
            assert (threading.get_ident() != caller) == is_async
            return read()

        with patch.object(chunk, "read", read_chunk):
            result = connection.content_part_buffer.append(buffer_id="old-buffer", data=chunk)
            if is_async:
                await result

    socket.send.assert_called_once()
    assert json.loads(socket.send.call_args.args[0]) == {**APPEND, "data": "YWJj"}


@pytest.mark.parametrize("api", [responses, beta_responses])
@pytest.mark.parametrize("is_async", [False, True])
async def test_audio_buffer_is_never_queued_for_a_replacement_socket(api, is_async):
    mock = AsyncMock if is_async else MagicMock
    original = MagicMock(send=mock(), close=mock())
    replacement = MagicMock(send=mock(), close=mock())

    async def reconnect_async(_query, _headers):
        with pytest.raises(OpenAIError, match="Cannot queue WebSocket audio buffer"):
            await connection.send(APPEND)
        with pytest.raises(OpenAIError, match="Cannot queue WebSocket audio buffer"):
            await connection.send_raw(json.dumps(USE_BUFFER).encode())
        await connection.send(TEXT)
        return replacement

    def reconnect_sync(_query, _headers):
        with pytest.raises(OpenAIError, match="Cannot queue WebSocket audio buffer"):
            connection.send(APPEND)
        with pytest.raises(OpenAIError, match="Cannot queue WebSocket audio buffer"):
            connection.send_raw(json.dumps(USE_BUFFER).encode())
        connection.send(TEXT)
        return replacement

    connection_type = api.AsyncResponsesConnection if is_async else api.ResponsesConnection
    connection = connection_type(
        original,
        make_ws=reconnect_async if is_async else reconnect_sync,
        on_reconnecting=lambda _: None,
        initial_delay=0,
    )
    result = connection.send(APPEND)
    if inspect.isawaitable(result):
        await result
    original.send.assert_called_once()
    assert json.loads(original.send.call_args.args[0]) == APPEND

    recovered = connection._reconnect(RuntimeError("socket closed"))
    assert await recovered if is_async else recovered
    replacement.send.assert_called_once()
    assert json.loads(replacement.send.call_args.args[0]) == TEXT


@pytest.mark.parametrize("api", [responses, beta_responses])
@pytest.mark.parametrize("is_async", [False, True])
async def test_append_cannot_cross_a_reconnect_during_file_read(api, is_async, tmp_path):
    chunk = tmp_path / "chunk.pcm"
    chunk.write_bytes(b"\x00")
    mock = AsyncMock if is_async else MagicMock
    original = MagicMock(send=mock(), close=mock())
    replacement = MagicMock(send=mock(), close=mock())
    connection_type = api.AsyncResponsesConnection if is_async else api.ResponsesConnection
    connection = connection_type(
        original, make_ws=mock(return_value=replacement), on_reconnecting=lambda _: None, initial_delay=0
    )

    # Complete the reconnect before returning the file bytes to the serializer.
    sync_read_bytes = Path.read_bytes
    async_read_bytes = anyio.Path.read_bytes

    def read_sync(path: Path) -> bytes:
        assert connection._reconnect(RuntimeError("socket closed"))
        return sync_read_bytes(path)

    async def read_async(path: anyio.Path) -> bytes:
        assert await connection._reconnect(RuntimeError("socket closed"))
        return await async_read_bytes(path)

    path_type = anyio.Path if is_async else Path
    with patch.object(path_type, "read_bytes", read_async if is_async else read_sync):
        with pytest.raises(OpenAIError, match="WebSocket audio buffer"):
            result = connection.content_part_buffer.append(buffer_id="old-buffer", data=chunk)
            if inspect.isawaitable(result):
                await result
    original.send.assert_not_called()
    replacement.send.assert_not_called()

    # A new send on the replacement is still valid.
    result = connection.content_part_buffer.append(buffer_id="new-buffer", data=chunk)
    if inspect.isawaitable(result):
        await result
    replacement.send.assert_called_once()
    assert json.loads(replacement.send.call_args.args[0]) == {**APPEND, "buffer_id": "new-buffer"}


@pytest.mark.parametrize("api", [responses, beta_responses])
@pytest.mark.parametrize("is_async", [False, True])
@pytest.mark.parametrize("max_retries", [0, 1])
async def test_audio_buffer_preconnect_queue(api, is_async, max_retries):
    manager_type = api.AsyncResponsesConnectionManager if is_async else api.ResponsesConnectionManager
    manager = manager_type(
        client=MagicMock(),
        extra_query={},
        extra_headers={},
        websocket_connection_options={},
        on_reconnecting=lambda _: None,
        max_retries=max_retries,
    )
    if max_retries:
        with pytest.raises(OpenAIError, match="Cannot queue WebSocket audio buffer"):
            manager.send(USE_BUFFER)
    else:
        manager.send(USE_BUFFER)
    manager.send(TEXT)

    mock = AsyncMock if is_async else MagicMock
    socket = MagicMock(send=mock(), close=mock())
    with patch.object(manager, "_connect_ws", mock(return_value=socket)):
        result = manager.enter()
        connection = await result if inspect.isawaitable(result) else result
    expected = [TEXT] if max_retries else [USE_BUFFER, TEXT]
    assert [json.loads(call.args[0]) for call in socket.send.call_args_list] == expected
    result = connection.close()
    if inspect.isawaitable(result):
        await result
