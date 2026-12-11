from __future__ import annotations

import json
from typing import Callable

from ._utils import is_dict, is_list
from ._exceptions import OpenAIError
from ._send_queue import SendQueue, reconnect_queue_validator
from .types.websocket_reconnection import ReconnectingEvent, ReconnectingOverrides


def create_audio_buffer_send_queue(
    *,
    max_bytes: int,
    on_reconnecting: Callable[[ReconnectingEvent], ReconnectingOverrides | None] | None,
    max_retries: int,
) -> SendQueue:
    return SendQueue(
        max_bytes=max_bytes,
        validate=reconnect_queue_validator(
            validate_queued_audio_buffer, reconnect=on_reconnecting is not None, max_retries=max_retries
        ),
    )


def validate_queued_audio_buffer(data: str | bytes) -> None:
    """Reject frames that depend on a specific WebSocket connection."""
    try:
        event = json.loads(str.__str__(data) if isinstance(data, str) else memoryview(data).tobytes())
    except (ValueError, RecursionError):
        return  # Raw non-JSON frames keep their existing transport behavior.
    if not is_dict(event):
        return
    uses_buffer = event.get("type") in (
        "content_part_buffer.create",
        "content_part_buffer.append",
        "content_part_buffer.delete",
    )
    input_items = event.get("input")
    if event.get("type") == "response.create" and is_list(input_items):
        for item in input_items:
            if not is_dict(item):
                continue
            content = item.get("content")
            if is_list(content) and any(
                is_dict(part) and part.get("type") == "content_part_buffer_reference" for part in content
            ):
                uses_buffer = True
                break
    if uses_buffer:
        raise OpenAIError("Cannot queue WebSocket audio buffer traffic with automatic reconnect enabled.")
