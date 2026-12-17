"""Retain the complete output, including opaque reasoning, across two stateless turns.

Set OPENAI_API_KEY and OPENAI_MODEL, then run python examples/stateless_responses.py.
Keep history private. This example requests text only. For parsed
responses, keep the typed output items so the SDK can omit parsed fields.
Tool calls need their matching results before you continue.
"""

import os
import sys
from typing import cast

from openai import OpenAI
from openai.types.responses import Response, ResponseInputParam, ResponseInputItemParam


class UnusableHistory(RuntimeError):
    """The first turn cannot be replayed safely."""


class UnusableFollowup(RuntimeError):
    """The second turn did not produce usable output."""


def valid_citation_index(index: object) -> bool:
    return type(index) is int and -(2**31) <= index < 2**31


def valid_annotation(annotation: object) -> bool:
    if not isinstance(annotation, dict) or not isinstance(annotation.get("type"), str):
        return False
    kind = annotation["type"]
    if not kind.strip():
        return False
    strings: tuple[str, ...]
    indices: tuple[str, ...]
    if kind == "file_citation":
        strings, indices = ("file_id", "filename"), ("index",)
    elif kind == "url_citation":
        strings, indices = ("url", "title"), ("start_index", "end_index")
    elif kind == "container_file_citation":
        strings, indices = ("container_id", "file_id", "filename"), ("start_index", "end_index")
    elif kind == "file_path":
        return isinstance(annotation.get("file_id"), str) and type(annotation.get("index")) is int
    else:
        return True  # Preserve future annotation types without interpreting them.
    return all(isinstance(annotation.get(key), str) for key in strings) and all(
        valid_citation_index(annotation.get(key)) for key in indices
    )


def completed_item(item: object) -> bool:
    if not isinstance(item, dict) or not isinstance(item.get("id"), str):
        return False
    content = item.get("content")
    if item.get("type") == "reasoning":
        if "status" in item and item["status"] != "completed":
            return False
        summary = item.get("summary")
        if not isinstance(summary, list):
            return False
        if not all(
            isinstance(part, dict) and part.get("type") == "summary_text" and isinstance(part.get("text"), str)
            for part in summary
        ):
            return False
        if "content" not in item:
            return True
        return isinstance(content, list) and all(
            isinstance(part, dict)
            and isinstance(part.get("type"), str)
            and part["type"].strip()
            and (part["type"] != "reasoning_text" or isinstance(part.get("text"), str))
            for part in content
        )
    if item.get("type") != "message" or item.get("status") != "completed" or item.get("role") != "assistant":
        return False
    if not isinstance(content, list) or not content:
        return False
    for part in content:
        if not isinstance(part, dict):
            return False
        if part.get("type") == "output_text":
            annotations = part.get("annotations")
            if not isinstance(part.get("text"), str) or not isinstance(annotations, list):
                return False
            if not all(valid_annotation(annotation) for annotation in annotations):
                return False
        elif part.get("type") != "refusal" or not isinstance(part.get("refusal"), str):
            return False
    return True


def completed_output(response: object) -> list[dict[str, object]] | None:
    if not isinstance(response, dict) or response.get("status") != "completed":
        return None
    if response.get("error") is not None or response.get("incomplete_details") is not None:
        return None
    output = response.get("output")
    if not isinstance(output, list) or not all(completed_item(item) for item in output):
        return None
    # Keep commentary in history, but do not treat it as the answer.
    if not any(item["type"] == "message" and item.get("phase") in (None, "final_answer") for item in output):
        return None
    return output


def append_output(history: ResponseInputParam, response: object) -> None:
    output = completed_output(response)
    if output is None:
        raise UnusableHistory("First turn did not complete with usable history.")
    for item in output:
        if item["type"] == "message" and item.get("phase") not in (None, "commentary", "final_answer"):
            raise UnusableHistory("Cannot replay an unrecognized message phase.")
        if item["type"] == "reasoning":
            encrypted = item.get("encrypted_content")
            if not isinstance(encrypted, str) or not encrypted:
                raise UnusableHistory("Cannot replay reasoning without encrypted content.")

    # Keep every item in order and preserve opaque values. Only created_by is output-only here.
    for item in output:
        data = {key: value for key, value in item.items() if key != "created_by"}
        history.append(cast(ResponseInputItemParam, data))


def two_turns(client: OpenAI, *, model: str) -> Response:
    history: ResponseInputParam = [{"role": "user", "content": "Remember the number 17."}]

    # Check the original JSON before parsing can turn a number into text or a boolean into an index.
    create = client.with_options(max_retries=0).responses.with_raw_response.create
    first = create(model=model, input=history, store=False, include=["reasoning.encrypted_content"])
    append_output(history, first.http_response.json())
    history.append({"role": "user", "content": "What number did I ask you to remember?"})
    second = create(model=model, input=history, store=False, include=["reasoning.encrypted_content"])
    if completed_output(second.http_response.json()) is None:
        raise UnusableFollowup
    return second.parse(to=Response)


def main(client: OpenAI, *, model: str) -> None:
    try:
        response = two_turns(client, model=model)
    except UnusableHistory:
        raise SystemExit("First turn has no usable history. Skipped the continuation.") from None
    except UnusableFollowup:
        raise SystemExit("Second turn did not return a completed response with usable output.") from None
    except Exception:
        # Transport and parsing errors can quote private data from either turn.
        raise SystemExit("Request failed. Check the outcome before trying again.") from None
    transformations = response.input_transformations
    if isinstance(transformations, list) and any(
        getattr(item, "type", None) == "reasoning" and getattr(item, "action", None) == "removed"
        for item in transformations
    ):
        print("The API removed at least one reasoning item from the second request.", file=sys.stderr)
    print("Second turn completed.")


if __name__ == "__main__":
    with OpenAI() as client:
        main(client, model=os.environ["OPENAI_MODEL"])
