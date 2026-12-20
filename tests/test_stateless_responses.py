from __future__ import annotations

import json
import traceback
from collections.abc import Iterator

import httpx2
import pytest

from openai import OpenAI, APIConnectionError
from examples.stateless_responses import main, two_turns

MESSAGE = {
    "type": "message",
    "id": "msg_test",
    "role": "assistant",
    "status": "completed",
    "content": [{"type": "output_text", "text": "synthetic-private-answer", "annotations": []}],
}
REASONING = {"type": "reasoning", "id": "rs_test", "summary": []}
REMOVAL = {"type": "reasoning", "action": "removed", "id": "rs_test", "reason": "turn_boundary"}


@pytest.mark.parametrize("opaque", [None, "synthetic-v1+/=", "synthetic-v2:☃"])
@pytest.mark.parametrize(
    "message",
    [
        MESSAGE,
        {**MESSAGE, "content": [{"type": "refusal", "refusal": "No."}]},
        {**MESSAGE, "content": [{"type": "output_text", "text": "", "annotations": []}]},
    ],
)
def test_two_turns_preserve_opaque_wire_state(
    opaque: str | None, message: dict[str, object], capsys: pytest.CaptureFixture[str]
) -> None:
    bodies: list[dict[str, object]] = []
    output = [message]
    if opaque is not None:
        output.insert(0, {**REASONING, "encrypted_content": opaque, "future_crypto": {"version": 2, "opaque": opaque}})

    def handle(request: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(request.content))
        items = [{**item, "created_by": "resp_test"} for item in output]
        return httpx2.Response(
            200, json={"id": "resp_test", "object": "response", "status": "completed", "output": items}
        )

    with OpenAI(api_key="synthetic-key", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        assert two_turns(client, model="synthetic-model").status == "completed"
    assert len(bodies) == 2
    assert all(body["store"] is False and body["include"] == ["reasoning.encrypted_content"] for body in bodies)
    second_input = bodies[1]["input"]
    assert isinstance(second_input, list)
    assert second_input[1:-1] == output
    assert all("previous_response_id" not in body for body in bodies)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("phase", ["final_answer", None])
def test_preserves_commentary_before_an_answer(phase: str | None) -> None:
    output = [
        {**MESSAGE, "id": "msg_progress", "phase": "commentary"},
        {**REASONING, "status": "completed", "content": [], "encrypted_content": "opaque"},
        {**MESSAGE, "phase": phase},
    ]
    requests: list[dict[str, object]] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(json.loads(request.content))
        return httpx2.Response(
            200, json={"id": "resp_test", "object": "response", "status": "completed", "output": output}
        )

    with OpenAI(api_key="fixture", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        two_turns(client, model="fixture")
    assert len(requests) == 2
    history = requests[1]["input"]
    assert isinstance(history, list)
    assert history[1:-1] == output
    assert "phase" not in history[0] and "phase" not in history[-1]


@pytest.mark.parametrize(
    ("transformations", "removed"),
    [
        (None, False),
        ([], False),
        (REMOVAL, False),
        ([None], False),
        ([{"type": "reasoning"}], False),
        ([{"action": "removed"}], False),
        ([REMOVAL], True),
        ([None, REMOVAL], True),
        ([REMOVAL, REMOVAL], True),
    ],
)
def test_command_reports_removed_reasoning_once(
    transformations: object, removed: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    sends = 0

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        body: dict[str, object] = {"id": "resp_test", "object": "response", "status": "completed", "output": [MESSAGE]}
        if sends == 1:
            body["output"] = [{**REASONING, "encrypted_content": "synthetic-private-opaque"}, MESSAGE]
        elif transformations is not None:
            body["input_transformations"] = transformations
        return httpx2.Response(200, json=body)

    with OpenAI(api_key="fixture", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        main(client, model="fixture")

    assert sends == 2
    captured = capsys.readouterr()
    assert captured.out == "Second turn completed.\n"
    assert captured.err == ("The API removed at least one reasoning item from the second request.\n" if removed else "")


@pytest.mark.parametrize("lost_turn", [1, 2])
def test_lost_body_does_not_replay_a_turn(lost_turn: int) -> None:
    class LostBody(httpx2.SyncByteStream):
        def __iter__(self) -> Iterator[bytes]:
            yield b'{"id":"resp_test",'
            raise httpx2.RemoteProtocolError("truncated response")

    sends = 0

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == lost_turn:
            return httpx2.Response(200, headers={"content-type": "application/json"}, stream=LostBody())
        return httpx2.Response(
            200, json={"id": "resp_test", "object": "response", "status": "completed", "output": [MESSAGE]}
        )

    with OpenAI(api_key="fixture", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        retries = client.max_retries
        with pytest.raises(APIConnectionError):
            two_turns(client, model="fixture")
        assert client.max_retries == retries
    assert sends == lost_turn


@pytest.mark.parametrize("status", ["failed", "incomplete"])
def test_noncompleted_first_turn_never_continues(status: str) -> None:
    sends = 0

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return httpx2.Response(200, json={"id": "resp_test", "object": "response", "status": status, "output": []})

    with OpenAI(api_key="synthetic-key", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        with pytest.raises(RuntimeError, match="First turn did not complete"):
            two_turns(client, model="synthetic-model")
    assert sends == 1


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"output": []},
        {"output": 1},
        {"output": [{**MESSAGE, "content": "synthetic-private-answer"}]},
        {"output": [{**MESSAGE, "role": "user"}]},
        {"output": [{**MESSAGE, "id": None}]},
        {"output": [{**MESSAGE, "content": [None]}]},
        {"output": [{**MESSAGE, "content": [{"type": "refusal", "refusal": None}]}]},
        {"output": [{**MESSAGE, "content": [{"type": "output_text", "annotations": []}]}]},
        {"output": [MESSAGE], "error": {"code": "server_error", "message": "synthetic-private-error"}},
        {"output": [MESSAGE], "incomplete_details": {"reason": "max_output_tokens"}},
        {"output": [{**MESSAGE, "content": [{"type": "output_text", "text": "", "annotations": [None]}]}]},
        {"output": [{**REASONING, "summary": [None], "encrypted_content": "opaque"}, MESSAGE]},
        {
            "output": [
                {**REASONING, "summary": [{"type": "summary_text", "text": None}], "encrypted_content": "opaque"},
                MESSAGE,
            ]
        },
        {"output": [MESSAGE, REASONING]},
        {"output": [{**MESSAGE, "phase": "unknown"}, {**MESSAGE, "id": "msg_answer", "phase": "final_answer"}]},
        {"output": [{**REASONING, "encrypted_content": None}, MESSAGE]},
        {"output": [{**REASONING, "encrypted_content": ""}, MESSAGE]},
        {"output": [{**REASONING, "encrypted_content": {"private": "synthetic-private-value"}}, MESSAGE]},
        {"output": [MESSAGE, {"type": "synthetic-private-unknown"}]},
    ],
)
def test_command_stops_on_unusable_history(fields: dict[str, object], capsys: pytest.CaptureFixture[str]) -> None:
    sends = 0

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        return httpx2.Response(200, json={"id": "resp_test", "object": "response", "status": "completed", **fields})

    with OpenAI(api_key="synthetic-key", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        with pytest.raises(SystemExit, match="history") as failure:
            main(client, model="synthetic-model")

    assert sends == 1
    captured = capsys.readouterr()
    assert "synthetic-private" not in captured.out + captured.err + "".join(traceback.format_exception(failure.value))


def annotated_output(annotation: dict[str, object]) -> list[dict[str, object]]:
    return [{**MESSAGE, "content": [{"type": "output_text", "text": "answer", "annotations": [annotation]}]}]


@pytest.mark.parametrize("turn", [1, 2])
@pytest.mark.parametrize(
    "bad_output",
    [
        annotated_output({"type": "file_citation", "index": 0, "filename": "fixture.txt"}),
        annotated_output({"type": "file_citation", "index": False, "filename": "fixture.txt", "file_id": "file_test"}),
        annotated_output({"type": "url_citation", "start_index": 0, "end_index": 2, "title": "fixture"}),
        annotated_output({"type": "file_citation", "index": 2**31, "filename": "fixture.txt", "file_id": "file_test"}),
        annotated_output({"type": "url_citation", "start_index": -(2**31) - 1, "end_index": 0, "title": "", "url": ""}),
        annotated_output({"type": " "}),
        [{**REASONING, "content": [{"type": ""}], "encrypted_content": "opaque"}, MESSAGE],
        [{**REASONING, "content": [{"type": "reasoning_text"}], "encrypted_content": "opaque"}, MESSAGE],
        [{**REASONING, "content": [None], "encrypted_content": "opaque"}, MESSAGE],
        [{**REASONING, "status": None, "encrypted_content": "opaque"}, MESSAGE],
        [{**REASONING, "content": None, "encrypted_content": "opaque"}, MESSAGE],
        [{**REASONING, "encrypted_content": "opaque"}],
        [{**MESSAGE, "phase": "commentary"}],
        [{**MESSAGE, "phase": "unknown"}],
    ],
)
def test_invalid_history_cannot_continue_or_claim_success(turn: int, bad_output: list[dict[str, object]]) -> None:
    sends = 0

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        output = bad_output if sends == turn else [MESSAGE]
        return httpx2.Response(
            200, json={"id": "resp_test", "object": "response", "status": "completed", "output": output}
        )

    with OpenAI(api_key="fixture", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        with pytest.raises(SystemExit, match="First turn" if turn == 1 else "Second turn"):
            main(client, model="fixture")
    assert sends == turn


@pytest.mark.parametrize("failure", ["incomplete", "malformed", "wrapper"])
def test_command_does_not_claim_it_skipped_a_sent_followup(failure: str, monkeypatch: pytest.MonkeyPatch) -> None:
    sends = 0

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        message = MESSAGE
        if sends == 2 and failure == "incomplete":
            message = {**MESSAGE, "status": "incomplete"}
        if sends == 2 and failure == "malformed":
            return httpx2.Response(200, content=b'{"synthetic-private":', headers={"content-type": "application/json"})
        return httpx2.Response(
            200, json={"id": "resp_test", "object": "response", "status": "completed", "output": [message]}
        )

    def fail_after_send(client: OpenAI, *, model: str) -> None:
        two_turns(client, model=model)
        raise RuntimeError("synthetic-private-wrapper")

    if failure == "wrapper":
        monkeypatch.setattr("examples.stateless_responses.two_turns", fail_after_send)
    expected = "Second turn" if failure == "incomplete" else "Request failed"
    with OpenAI(api_key="synthetic-key", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        with pytest.raises(SystemExit, match=expected) as exit_info:
            main(client, model="synthetic-model")
    assert sends == 2
    diagnostic = "".join(traceback.format_exception(exit_info.value))
    assert "Skipped" not in diagnostic
    assert "synthetic-private" not in diagnostic


def test_numeric_encrypted_content_is_never_replayed_as_a_string() -> None:
    sends = 0

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        output = [{**REASONING, "encrypted_content": 123}, MESSAGE]
        return httpx2.Response(
            200, json={"id": "resp_test", "object": "response", "status": "completed", "output": output}
        )

    with OpenAI(api_key="fixture", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        with pytest.raises(SystemExit):
            main(client, model="fixture")
    assert sends == 1


@pytest.mark.parametrize("rejected_turn", [1, 2])
def test_command_keeps_api_errors_private(rejected_turn: int, capsys: pytest.CaptureFixture[str]) -> None:
    sends = 0

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if sends == rejected_turn:
            return httpx2.Response(400, json={"error": {"message": "synthetic-private-input"}})
        return httpx2.Response(
            200, json={"id": "resp_test", "object": "response", "status": "completed", "output": [MESSAGE]}
        )

    with OpenAI(api_key="synthetic-key", http_client=httpx2.Client(transport=httpx2.MockTransport(handle))) as client:
        with pytest.raises(SystemExit, match="Request failed") as failure:
            main(client, model="synthetic-model")

    assert sends == rejected_turn
    captured = capsys.readouterr()
    diagnostic = "".join(traceback.format_exception(failure.value))
    assert "synthetic-private-input" not in captured.out + captured.err + diagnostic
