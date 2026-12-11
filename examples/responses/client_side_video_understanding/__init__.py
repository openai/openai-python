"""Ask a question about a trusted local video using the Responses API."""

from __future__ import annotations

from typing import cast
from pathlib import Path

from openai import OpenAI
from openai.types.responses import (
    ResponseInputParam,
    ResponseVideoReadCall,
    ResponseInputItemParam,
    ResponseVideoMetadataCall,
)

from .media import MAX_INLINE_BYTES, LocalVideo

VIDEO_ID = "clip"


def ask_video(client: OpenAI, path: str | Path, question: str, *, model: str) -> str:
    """Send a reference, fulfill video calls locally, and return the final answer."""
    if not question.strip():
        raise ValueError("Provide a question about the video.")

    video = LocalVideo(path)
    history: ResponseInputParam = [
        {
            "role": "user",
            "content": [
                {"type": "input_text", "text": question},
                {"type": "input_video_reference", "execution": "client", "video_id": VIDEO_ID},
            ],
        }
    ]

    remaining = MAX_INLINE_BYTES
    while True:
        response = client.responses.create(
            model=model,
            input=history,
            tools=[{"type": "video_read", "execution": "client"}],
            parallel_tool_calls=False,
            store=False,
            include=["reasoning.encrypted_content"],
        )
        if response.status != "completed":
            raise RuntimeError(f"The response did not complete (status: {response.status}).")

        calls = [
            item for item in response.output if isinstance(item, (ResponseVideoMetadataCall, ResponseVideoReadCall))
        ]
        if not calls:
            if response.output_text:
                return response.output_text
            for item in response.output:
                if item.type == "message":
                    for part in item.content:
                        if part.type == "refusal":
                            return part.refusal
            raise RuntimeError("The model returned no answer.")

        for call in calls:
            # Only the caller chooses the file. Never open a model-supplied path.
            # The only tool and reference are local. A read can omit execution.
            implicit_client = call.type == "video_read_call" and call.execution is None
            if (
                (call.execution != "client" and not implicit_client)
                or call.file_id is not None
                or call.video_id != VIDEO_ID
                or not call.call_id
            ):
                raise ValueError("Unexpected video call or unknown video reference.")

        # Replay the full output in order, including encrypted reasoning. A read
        # can omit execution in the response, but the replay input requires it.
        for item in response.output:
            replay = item.to_dict()
            if isinstance(item, ResponseVideoReadCall):
                replay["execution"] = "client"
            history.append(cast(ResponseInputItemParam, replay))

        for call in calls:
            if call.type == "video_metadata_call":
                history.append(
                    {
                        "type": "video_metadata_call_output",
                        "execution": "client",
                        "call_id": call.call_id,
                        "output": video.metadata,
                    }
                )
            else:
                if call.status != "completed":
                    raise ValueError("The video read call is incomplete.")
                result = video.read(call, remaining)
                if not isinstance(result, str):
                    # These data URLs will be replayed on every subsequent request.
                    remaining -= sum(len(frame["image_url"]) for frame in result.get("frames", []))
                    if "audio" in result:
                        remaining -= len(result["audio"]["audio_url"])
                history.append(
                    {
                        "type": "video_read_call_output",
                        "execution": "client",
                        "call_id": call.call_id,
                        "status": "completed",
                        "output": result,
                    }
                )
