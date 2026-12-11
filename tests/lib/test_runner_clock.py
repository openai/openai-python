from __future__ import annotations

from typing import Any, cast

import pytest

from openai.lib.responses_tool_runner import ToolRunnerError, ResponsesToolCheckpoint
from openai.types.responses.response_create_params import ResponseCreateParamsNonStreaming

from .test_responses_tool_runner import FINAL, PARAMS, fn, run, resp

NOW = "2026-12-09T12:34:56.123456789Z"
CUTOFF = "2026-12-10T12:34:56.123456789Z"
TIMING: list[dict[str, object]] = [
    {"type": "reasoning_deadline", "id": "rd_1", "deadline": CUTOFF, "reason": "activated"},
    {"type": "current_time_reminder", "id": "ctr_1", "current_time": NOW},
    {"type": "clock_call", "id": "cc_1", "call_id": "clock_1"},
    {"type": "clock_call_output", "id": "cco_1", "call_id": "clock_1", "output": NOW},
]
PRIOR_FUNCTION: list[dict[str, object]] = [
    fn("record", "clock_1", text="done"),
    {"type": "function_call_output", "call_id": "clock_1", "output": "done"},
]
CLOCK: ResponseCreateParamsNonStreaming = {
    **PARAMS,
    "tools": [{"type": "clock"}],
    "reasoning": {"experimental": {"persistent": {"deadline": "24h"}}},
}


@pytest.mark.parametrize("lane", ["sync", "async"])
@pytest.mark.parametrize("stream", [False, True])
async def test_clock_and_timing_survive_resume(lane: str, stream: bool) -> None:
    effects: list[str] = []
    requests: list[dict[str, Any]] = []
    checkpoints: list[ResponsesToolCheckpoint] = []
    first = resp([*TIMING, fn("record", "call_local", text="once")], "resp_1")
    result = await run(
        lane,
        None,
        [first, FINAL],
        requests,
        params=CLOCK,
        stream=stream,
        eager=stream,
        save=checkpoints.append,
        effects=effects,
    )
    assert result.id == "resp_final"
    assert requests[0]["reasoning"] == CLOCK["reasoning"]
    assert {"type": "clock"} in requests[0]["tools"]
    assert requests[1]["input"][1:5] == TIMING
    assert effects == ["once"]
    boundary = next(c for c in checkpoints if c["phase"] == "boundary" and c["returned_call_ids"] == ["call_local"])
    resumed: list[dict[str, Any]] = []
    await run(
        lane,
        None,
        [FINAL],
        resumed,
        params={**CLOCK, "input": "Continue"},
        stream=stream,
        eager=stream,
        resume=boundary,
        save=checkpoints.append,
        effects=effects,
    )
    assert resumed[0]["input"] == [*requests[1]["input"], {"role": "user", "content": "Continue"}]
    assert effects == ["once"]


@pytest.mark.parametrize("lane", ["sync", "async"])
async def test_leap_day_utc_offset_and_fraction_survive_replay(lane: str) -> None:
    reminder = {**TIMING[1], "current_time": "2028-02-29T23:59:59.123456789+00:00"}
    requests: list[dict[str, Any]] = []
    first = resp([reminder, fn("record", "call_local", text="once")], "resp_1")
    await run(lane, None, [first, FINAL], requests, params=CLOCK)
    assert reminder in requests[1]["input"]


@pytest.mark.parametrize("lane", ["sync", "async"])
async def test_invalid_restored_deadline_does_not_consume_a_request(lane: str) -> None:
    saved: list[ResponsesToolCheckpoint] = []
    requests: list[dict[str, Any]] = []
    await run(lane, None, [FINAL], [], save=saved.append, max_steps=3)
    boundary = next(c for c in saved if c["phase"] == "boundary")
    invalid = cast(ResponsesToolCheckpoint, {**boundary, "history": [{**TIMING[0], "deadline": "24hZ"}]})
    saved.clear()
    with pytest.raises(ValueError):
        await run(lane, None, [FINAL], requests, save=saved.append, resume=invalid, max_steps=3)
    assert saved == []
    assert requests == []


@pytest.mark.parametrize("lane", ["sync", "async"])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    "item",
    [
        {**TIMING[0], "reason": "other"},
        {**TIMING[0], "deadline": "24h"},
        {**TIMING[1], "current_time": None},
        {**TIMING[2], "call_id": ""},
        {**TIMING[3], "output": "later"},
        {**TIMING[3], "output": "laterZ"},
        {**TIMING[3], "output": "+00:00"},
        {**TIMING[1], "current_time": "2026-02-29T12:34:56Z"},
        {**TIMING[0], "deadline": "2026-12-10T24:00:00+00:00"},
    ],
)
async def test_bad_timing_stops_before_local_effects(lane: str, stream: bool, item: dict[str, object]) -> None:
    effects: list[str] = []
    with pytest.raises(ToolRunnerError):
        await run(
            lane,
            None,
            [resp([fn("record", "call_local", text="no"), item], "resp_1")],
            [],
            params=CLOCK,
            stream=stream,
            eager=stream,
            effects=effects,
        )
    assert effects == []


@pytest.mark.parametrize("lane", ["sync", "async"])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize(
    "items",
    [
        [TIMING[2], {**TIMING[3], "call_id": "clock_2"}],
        [TIMING[3], TIMING[2]],
        [TIMING[2], TIMING[3], {**TIMING[3], "id": "cco_2"}],
        [TIMING[2], {**TIMING[2], "id": "cc_2"}, TIMING[3]],
        [{**TIMING[2], "call_id": "call_local"}, {**TIMING[3], "call_id": "call_local"}],
        [TIMING[2]],
    ],
)
async def test_mismatched_clock_blocks_sibling_effects(lane: str, stream: bool, items: list[dict[str, object]]) -> None:
    effects: list[str] = []
    requests: list[dict[str, Any]] = []
    first = resp([fn("record", "call_local", text="no"), *items], "resp_1")
    with pytest.raises(ToolRunnerError, match="clock"):
        await run(lane, None, [first, FINAL], requests, params=CLOCK, stream=stream, eager=stream, effects=effects)
    assert effects == []
    assert len(requests) == 1


@pytest.mark.parametrize("lane", ["sync", "async"])
@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("save", [False, True])
@pytest.mark.parametrize(
    ("prior", "repeated"),
    [
        (TIMING[2:], [{**TIMING[2], "id": "cc_2"}, {**TIMING[3], "id": "cco_2"}]),
        (PRIOR_FUNCTION, TIMING[2:]),
        (TIMING[2:], [fn("record", "clock_1", text="no")]),
    ],
    ids=["clock-to-clock", "function-to-clock", "clock-to-function"],
)
async def test_reused_clock_call_id_blocks_sibling_effects(
    lane: str, stream: bool, save: bool, prior: list[dict[str, object]], repeated: list[dict[str, object]]
) -> None:
    effects: list[str] = []
    requests: list[dict[str, Any]] = []
    saved: list[ResponsesToolCheckpoint] = []
    history = cast(ResponseCreateParamsNonStreaming, {**CLOCK, "input": prior})
    second = resp([fn("record", "call_second", text="no"), *repeated], "resp_2")
    with pytest.raises(ToolRunnerError, match="clock|duplicate"):
        await run(
            lane,
            None,
            [second, FINAL],
            requests,
            params=history,
            stream=stream,
            eager=stream,
            effects=effects,
            save=saved.append if save else None,
        )
    assert effects == []
    assert len(requests) == 1


@pytest.mark.parametrize("lane", ["sync", "async"])
async def test_initial_history_cannot_share_a_clock_id_with_a_local_call(lane: str) -> None:
    requests: list[dict[str, Any]] = []
    saved: list[ResponsesToolCheckpoint] = []
    history = cast(ResponseCreateParamsNonStreaming, {**CLOCK, "input": [*TIMING[2:], *PRIOR_FUNCTION]})
    with pytest.raises(ValueError, match="clock"):
        await run(lane, None, [FINAL], requests, params=history, save=saved.append)
    assert requests == []
    assert saved == []


@pytest.mark.parametrize("lane", ["sync", "async"])
async def test_restored_clock_result_needs_a_matching_call(lane: str) -> None:
    saved: list[ResponsesToolCheckpoint] = []
    requests: list[dict[str, Any]] = []
    first = resp([*TIMING, fn("record", "call_local", text="once")], "resp_1")
    await run(lane, None, [first, FINAL], [], params=CLOCK, save=saved.append, max_steps=3)
    boundary = next(c for c in saved if c["phase"] == "boundary" and c["returned_call_ids"] == ["call_local"])
    history = [
        {**item, "call_id": "clock_2"} if item.get("type") == "clock_call_output" else item
        for item in boundary["history"]
    ]
    invalid = cast(ResponsesToolCheckpoint, {**boundary, "history": history})
    saved.clear()
    with pytest.raises(ValueError, match="clock"):
        await run(lane, None, [FINAL], requests, params=CLOCK, save=saved.append, resume=invalid, max_steps=3)
    assert saved == []
    assert requests == []


@pytest.mark.parametrize("lane", ["sync", "async"])
async def test_clock_results_can_complete_out_of_order(lane: str) -> None:
    pair = [
        TIMING[2],
        {**TIMING[2], "id": "cc_2", "call_id": "clock_2"},
        {**TIMING[3], "id": "cco_2", "call_id": "clock_2"},
        TIMING[3],
    ]
    result = await run(lane, None, [resp(pair, "resp_done")], [], params=CLOCK)
    assert result.id == "resp_done"


@pytest.mark.parametrize("lane", ["sync", "async"])
async def test_clock_must_be_declared_and_reminders_are_not_an_answer(lane: str) -> None:
    with pytest.raises(ToolRunnerError, match="declaration"):
        await run(lane, None, [resp(TIMING[2:], "resp_1")], [])
    with pytest.raises(ToolRunnerError, match="no completed final message"):
        await run(lane, None, [resp(TIMING[:2], "resp_1")], [], params=CLOCK)


@pytest.mark.parametrize("lane", ["sync", "async"])
@pytest.mark.parametrize("stream", [False, True])
async def test_hosted_clock_needs_no_local_reply(lane: str, stream: bool) -> None:
    requests: list[dict[str, Any]] = []
    effects: list[str] = []
    message: dict[str, object] = {
        "id": "msg",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [],
    }
    reply = resp([*TIMING, message], "resp_done")
    result = await run(lane, None, [reply], requests, params=CLOCK, stream=stream, eager=stream, effects=effects)
    assert result.id == "resp_done"
    assert [item.to_dict() for item in result.output[:4]] == TIMING
    assert len(requests) == 1
    assert effects == []

    with pytest.raises(ToolRunnerError, match="clock call without a matching result"):
        await run(lane, None, [resp(TIMING[2:3], "resp_call")], [], params=CLOCK, stream=stream)


@pytest.mark.parametrize("lane", ["sync", "async"])
@pytest.mark.parametrize("stream", [False, True])
async def test_completed_clock_result_can_end_the_run(lane: str, stream: bool) -> None:
    requests: list[dict[str, Any]] = []
    effects: list[str] = []
    reply = resp(TIMING[2:], "resp_clock")
    result = await run(lane, None, [reply], requests, params=CLOCK, stream=stream, eager=stream, effects=effects)
    assert result.id == "resp_clock"
    assert [item.to_dict() for item in result.output] == TIMING[2:]
    assert len(requests) == 1
    assert effects == []


@pytest.mark.parametrize("lane", ["sync", "async"])
@pytest.mark.parametrize("stream", [False, True])
async def test_clock_result_leaves_a_pending_local_call_runnable(lane: str, stream: bool) -> None:
    requests: list[dict[str, Any]] = []
    effects: list[str] = []
    first = resp([fn("record", "call_local", text="once"), *TIMING[2:]], "resp_local")
    result = await run(lane, None, [first, FINAL], requests, params=CLOCK, stream=stream, eager=stream, effects=effects)
    assert result.id == "resp_final"
    assert len(requests) == 2
    assert effects == ["once"]
