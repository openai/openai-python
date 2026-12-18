from __future__ import annotations

import re
import json
import time
import asyncio
import threading
from types import TracebackType
from typing import Any, Literal, Generator, cast
from weakref import WeakSet
from contextlib import contextmanager
from collections import deque
from dataclasses import dataclass
from typing_extensions import Self

from ..._types import omit
from ..._utils import maybe_transform, async_maybe_transform
from ..._compat import model_copy
from ..._models import BaseModel
from ..._exceptions import WebSocketConnectionClosedError
from ...types.responses import Response, ResponseStreamEvent
from ..streaming.responses import ResponseStreamState
from ...resources.responses.responses import ResponsesConnection, AsyncResponsesConnection
from ...types.responses.responses_client_event import ResponsesClientEvent
from ...types.responses.responses_server_event import ResponsesServerEvent, ResponseWsErrorErrorDetails
from ...types.responses.responses_client_event_param import ResponsesClientEventParam


@dataclass(frozen=True)
class ResponsesWebSocketLimits:
    """Application-selected limits for the opt-in session, not server limits.

    Byte counts use received message bytes, before parsing. They bound
    buffered event data, not transport framing, decoding, or Python object overhead.
    ``max_response_bytes`` optionally bounds the total event data fed into one
    accumulator; its default of ``None`` leaves response accumulation uncapped.
    Choose values appropriate to your output, including images and tool results.
    """

    max_lanes: int
    max_events_per_lane: int
    max_events: int
    max_bytes_per_lane: int
    max_bytes: int
    max_response_bytes: int | None = None

    def __post_init__(self) -> None:
        for name, value in vars(self).items():
            if name == "max_response_bytes" and value is None:
                continue
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError("WebSocket session limits must be positive integers")


class ResponsesWebSocketBufferError(RuntimeError):
    """A session or response exceeded an application-selected buffer limit."""


class ResponsesWebSocketError(RuntimeError):
    """A request-scoped protocol error. The original event is available as ``event``."""

    def __init__(self, event: ResponsesServerEvent) -> None:
        super().__init__("The Responses WebSocket request returned an error event")
        self.event = event


_claimed: WeakSet[object] = WeakSet()
_claim_lock = threading.Lock()


def _claim(connection: object) -> None:
    with _claim_lock:
        if connection in _claimed:
            raise RuntimeError("This connection already has a WebSocket session")
        _claimed.add(connection)


def _release(connection: object) -> None:
    with _claim_lock:
        _claimed.discard(connection)


def _field(event: object, name: str) -> Any:
    return cast("dict[str, Any]", event).get(name) if isinstance(event, dict) else getattr(event, name, None)


def _referenced_buffers(data: object) -> frozenset[str]:
    items = _field(data, "input")
    if not isinstance(items, (list, tuple)):
        return frozenset()

    ids: set[str] = set()
    for item in items:
        content = _field(item, "content")
        if not isinstance(content, (list, tuple)):
            continue
        for part in content:
            if _field(part, "type") == "content_part_buffer_reference":
                buffer_id = _field(part, "buffer_id")
                if not isinstance(buffer_id, str) or not buffer_id:
                    raise ValueError("content_part_buffer_reference requires a non-empty string buffer_id")
                ids.add(buffer_id)
    return frozenset(ids)


_BUFFER_COMMANDS = ("content_part_buffer.create", "content_part_buffer.append", "content_part_buffer.delete")


def _command(event: ResponsesClientEvent | ResponsesClientEventParam, stream_id: str | None) -> dict[str, Any]:
    data = event.to_dict(exclude_unset=True) if isinstance(event, BaseModel) else dict(event)
    if data.get("type") in ("response.create", *_BUFFER_COMMANDS):
        if "stream_id" in data and data["stream_id"] != stream_id:
            raise ValueError("The command stream_id does not match its lane")
        if stream_id is not None:
            data["stream_id"] = stream_id
    return data


def _serialize_command(payload: object) -> tuple[str, frozenset[str] | None, bool]:
    # Inspect the transformed input so one-shot iterables are consumed only once.
    kind = _field(payload, "type")
    buffer_ids = _referenced_buffers(payload) if kind == "response.create" else None
    return json.dumps(payload), buffer_ids, kind in _BUFFER_COMMANDS


@dataclass
class _ControlErrors:
    # Queued errors share this decision so a later reply can disambiguate
    # them even when the reader is ahead of (or behind) the consumer.
    count: int = 0
    outcome: Literal["pending", "buffer_only", "steer"] = "pending"


class _Accumulator:
    def __init__(self, limit: int | None) -> None:
        self.limit = limit
        self.size = 0
        self.state: ResponseStreamState[object] | None = None
        self.final: Response | None = None
        self.error: Exception | None = None
        self.steer_error: ResponsesServerEvent | None = None
        self.possible_steer_error: tuple[_ControlErrors, ResponsesServerEvent] | None = None

    def add_control_error(self, errors: _ControlErrors, event: ResponsesServerEvent) -> None:
        if self.state is None or self.steer_error is not None or errors.outcome == "buffer_only":
            return
        # Keep the first confirmed rejection. Only an earlier pending group
        # can take precedence, and a later reply can still rule that group out.
        if errors.outcome == "steer":
            self.steer_error = event
        elif self.possible_steer_error is None or self.possible_steer_error[0].outcome == "buffer_only":
            self.possible_steer_error = (errors, event)

    def raise_if_failed(self) -> None:
        if self.error is not None:
            raise self.error
        if self.possible_steer_error is not None:
            errors, event = self.possible_steer_error
            if errors.outcome != "buffer_only":
                raise ResponsesWebSocketError(event)
        if self.steer_error is not None:
            raise ResponsesWebSocketError(self.steer_error)

    def add(self, event: ResponsesServerEvent, size: int) -> None:
        kind = _field(event, "type")
        if kind == "response.created":
            self.size = 0
            self.final = None
            self.error = None
            self.steer_error = None
            self.possible_steer_error = None
            self.state = ResponseStreamState(input_tools=omit, text_format=omit)
        if kind == "error":
            self.state = None
            self.size = 0
            self.final = None
            self.error = ResponsesWebSocketError(event)
            return
        if self.error is not None:
            return
        # Finalized items and the terminal response are authoritative. WebSocket
        # deltas need not include all of the SSE item/part setup events, so feed
        # only these compatible events to the existing final-response accumulator.
        # Unknown events and deltas remain available untouched to the caller.
        compatible = kind in {
            "response.created",
            "response.output_item.done",
            "response.completed",
        }
        terminal = kind in {"response.completed", "response.failed", "response.incomplete"}
        if terminal and _field(event, "response") is None:
            raise ValueError("Terminal WebSocket event is missing response")
        if compatible or terminal:
            self.size += size
            if self.limit is not None and self.size > self.limit:
                self.state = None
                self.final = None
                raise ResponsesWebSocketBufferError("Response accumulation exceeded max_response_bytes")
        if self.state is not None and compatible:
            initial = _field(event, "response") if kind == "response.created" else None
            if type(initial) is Response and type(initial.id) is str and initial.output == []:
                # The private snapshot retains only the immutable ID from this event.
                self.state._output_only = True
                owned = event
            else:
                # Finalized items must stay independent of the raw event visible to callers.
                owned = model_copy(event, deep=True)
            self.state.handle_event(cast(ResponseStreamEvent, owned))
        if terminal:
            self.final = cast(Response, _field(event, "response"))
            if kind == "response.completed" and self.state is not None:
                self.final = self.state._completed_response
            elif self.state is not None and getattr(self.final, "output", None) is None:
                self.final = model_copy(self.final)
                self.final.output = [
                    self.state._completed_output[index] for index in sorted(self.state._completed_output)
                ]
            self.state = None
            self.size = 0


class _LaneState:
    def __init__(self, stream_id: str | None, limit: int | None) -> None:
        self.stream_id = stream_id
        self.queue: deque[tuple[ResponsesServerEvent, int, bool | _ControlErrors]] = deque()
        self.size = 0
        self.closed = False
        self.failure: ResponsesWebSocketBufferError | None = None
        self.in_flight = False
        # A queued terminal still blocks a new create until it is consumed,
        # but later replies can no longer belong to that response.
        self.awaiting_terminal = False
        self.closed_connection: object | None = None
        self.received_generation = 0
        self.consumed_generation = 0
        self.wake = asyncio.Event()
        self.accumulator = _Accumulator(limit)
        self.pending_buffer_ids: frozenset[str] | None = None
        self._send_lock = threading.Lock()
        self.command_connection: object | None = None
        self.unanswered_steers = 0
        self.pending_buffer_commands = 0
        self.unassigned_control_errors: _ControlErrors | None = None
        self.buffer_commands_before_create = 0

    @contextmanager
    def sending(self) -> Generator[None, None, None]:
        # Reserve and write in the same order. Neither the reader nor recovery
        # needs this lock, and a competing sender never blocks the event loop.
        if not self._send_lock.acquire(blocking=False):
            raise RuntimeError("A send is already in progress on this lane")
        try:
            yield
        finally:
            self._send_lock.release()

    def reset_commands(self, connection: object) -> None:
        if self.command_connection is not connection:
            # The create may still be in flight, but buffer IDs are socket-local.
            self.pending_buffer_ids = None
            self.pending_buffer_commands = 0
            self.unassigned_control_errors = None
            self.buffer_commands_before_create = 0
            self.unanswered_steers = 0
            self.command_connection = connection

    def check_control_errors(self) -> None:
        # A reply to a new command could otherwise be mistaken for evidence
        # about a command that was already outstanding when the error arrived.
        if self.unassigned_control_errors is not None:
            raise RuntimeError("Wait for the remaining buffer and steering replies before sending another command")

    def reconcile_control_errors(self) -> None:
        errors = self.unassigned_control_errors
        if errors is None:
            return
        # No new candidates can join this group. Wait until only one kind
        # remains or all outstanding commands have received replies.
        remaining = self.pending_buffer_commands + self.unanswered_steers - errors.count
        if remaining and self.pending_buffer_commands and self.unanswered_steers:
            return
        errors.outcome = "steer" if self.unanswered_steers else "buffer_only"
        self.pending_buffer_commands = min(self.pending_buffer_commands, remaining)
        self.unanswered_steers = min(self.unanswered_steers, remaining)
        self.unassigned_control_errors = None

    def consume_control_reply(self, event: ResponsesServerEvent) -> bool | _ControlErrors:
        """Attribute replies on receipt, before another command can change their meaning."""
        kind = _field(event, "type")
        if kind == "error" and _field(event, "sequence_number") is None:
            # An outstanding control can fail validation without any buffer
            # metadata. Only controls sent before a pending create take priority.
            pending = self.pending_buffer_ids
            earlier = self.pending_buffer_commands if pending is None else self.buffer_commands_before_create
            error = _field(event, "error")
            details = _field(error, "details")
            buffer_id = _field(details, "buffer_id")
            param = _field(error, "param")
            # The details object itself identifies a buffer error. Both fields are optional.
            buffer_context = (
                isinstance(details, (dict, ResponseWsErrorErrorDetails))
                or param == "buffer_id"
                or _field(error, "code") == "buffer_not_found"
            )
            if not buffer_context:
                if _field(error, "misalignment") is not None:
                    return False
                # Validation can reject a steer before it gets an ID. A pending
                # create can also fail on previous_response_id or input. Once created,
                # a parent still needs its own terminal event, even if the only
                # outstanding command was rejected without naming a parameter.
                steer_field = param in ("previous_response_id", "input") or (
                    isinstance(param, str) and param.startswith(("input.", "input["))
                )
                shared_field = param in (None, "type", "stream_id")
                if self.unanswered_steers and pending is None and (steer_field or (shared_field and not earlier)):
                    self.unanswered_steers -= 1
                    self.reconcile_control_errors()
                    # Surface the error to an active collector without
                    # completing the parent or failing a later create.
                    return _ControlErrors(count=1, outcome="steer") if self.awaiting_terminal else True
                # A steer can fail on the default lane even when sent from a
                # named lane. Do not spend a buffer reply on a competing error.
                if not earlier:
                    return False
                buffer_field = param == "data" or (isinstance(param, str) and param.split(".", 1)[0] == "content")
                if not buffer_field:
                    if not shared_field:
                        return False
                    if self.unanswered_steers:
                        if pending is not None:
                            return False
                        errors = self.unassigned_control_errors or _ControlErrors()
                        self.unassigned_control_errors = errors
                        errors.count += 1
                        self.reconcile_control_errors()
                        return errors if self.awaiting_terminal else True
            elif not earlier and pending and (not isinstance(buffer_id, str) or buffer_id in pending):
                return False
        elif kind not in ("content_part_buffer.created", "content_part_buffer.appended", "content_part_buffer.deleted"):
            return False

        self.pending_buffer_commands = max(0, self.pending_buffer_commands - 1)
        self.buffer_commands_before_create = max(0, self.buffer_commands_before_create - 1)
        self.reconcile_control_errors()
        return kind == "error"


class _Router:
    def __init__(
        self,
        limits: ResponsesWebSocketLimits,
        connection: ResponsesConnection | AsyncResponsesConnection,
        *,
        isolate_lane_overflow: bool = False,
    ) -> None:
        self.connection = connection
        self.limits = limits
        self.isolate_lane_overflow = isolate_lane_overflow
        self.condition = threading.Condition()
        self.lanes: dict[str | None, _LaneState] = {}
        self.events = 0
        self.size = 0
        self.ended = False
        self.error: BaseException | None = None
        self.default = self.register(None)

    def register(self, stream_id: object) -> _LaneState:
        if stream_id is not None and (
            not isinstance(stream_id, str) or re.fullmatch(r"[A-Za-z0-9_.-]{1,256}", stream_id) is None
        ):
            raise ValueError("stream_id must be None or 1–256 ASCII letters, digits, underscores, hyphens or periods")
        with self.condition:
            if self.ended:
                raise RuntimeError("The WebSocket session has ended")
            if stream_id in self.lanes:
                raise ValueError("A lane with this stream_id is already registered")
            if len(self.lanes) >= self.limits.max_lanes:
                raise ResponsesWebSocketBufferError("The session exceeded max_lanes")
            lane = _LaneState(stream_id, self.limits.max_response_bytes)
            self.lanes[stream_id] = lane
            if stream_id is None:
                self.default = lane
            return lane

    def detach(self, lane: _LaneState) -> None:
        with self.condition:
            if lane.closed:
                return
            lane.closed = True
            lane.closed_connection = self.connection._connection
            self.events -= len(lane.queue)
            self.size -= lane.size
            lane.queue.clear()
            lane.size = 0
            lane.pending_buffer_ids = None
            lane.command_connection = None
            lane.accumulator = _Accumulator(self.limits.max_response_bytes)
            # A terminal can be followed by an automatic steering successor.
            # Keep every registered ID and its max_lanes slot until reconnect.
            lane.wake.set()
            self.condition.notify_all()

    def _fail(self, lane: _LaneState) -> None:
        if not lane.closed:
            lane.failure = ResponsesWebSocketBufferError("The lane exceeded its buffered event limits")
            self.detach(lane)

    def reconnected(self, connection: object) -> None:
        with self.condition:
            for stream_id, lane in list(self.lanes.items()):
                lane.reset_commands(connection)
                if lane.closed and lane.closed_connection is not connection:
                    # A lane closed on the new socket must survive cleanup,
                    # including when it was registered before reconnect.
                    del self.lanes[stream_id]

    def dispatch(self, event: ResponsesServerEvent, size: int) -> None:
        with self.condition:
            if self.ended:
                return
            # Steering replies follow the parent response, even when a different
            # lane sent the command. A failure with an ID follows an acceptance
            # and must not consume another submission's acknowledgement.
            kind = _field(event, "type")
            if self.default.unanswered_steers and (
                kind == "response.steer.accepted"
                or (kind == "response.steer.failed" and _field(_field(event, "steer"), "id") is None)
            ):
                self.default.unanswered_steers -= 1
                self.default.reconcile_control_errors()
            stream_id = _field(event, "stream_id")
            lane = self.lanes.get(stream_id, self.default)
            if lane.failure is not None:
                return
            if lane.closed:
                lane = self.default
            if lane.closed:
                return
            if self.isolate_lane_overflow:
                if (
                    len(lane.queue) >= self.limits.max_events_per_lane
                    or lane.size + size > self.limits.max_bytes_per_lane
                    or size > self.limits.max_bytes
                ):
                    self._fail(lane)
                    return
            elif (
                len(lane.queue) >= self.limits.max_events_per_lane
                or self.events >= self.limits.max_events
                or lane.size + size > self.limits.max_bytes_per_lane
                or self.size + size > self.limits.max_bytes
            ):
                raise ResponsesWebSocketBufferError("The session exceeded its buffered event limits")
            control_error = stream_id == lane.stream_id and lane.consume_control_reply(event)
            lane.queue.append((event, size, control_error))
            if stream_id == lane.stream_id and not control_error:
                if kind in {
                    "response.created",
                    "response.completed",
                    "response.failed",
                    "response.incomplete",
                    "error",
                }:
                    lane.pending_buffer_ids = None
                    lane.awaiting_terminal = kind == "response.created"
                if kind == "response.created":
                    lane.received_generation += 1
                    lane.in_flight = True
            lane.size += size
            self.size += size
            self.events += 1
            if self.isolate_lane_overflow:
                while self.events > self.limits.max_events or self.size > self.limits.max_bytes:
                    byte_pressure = self.size > self.limits.max_bytes
                    largest, largest_size = lane, 0
                    for candidate in self.lanes.values():
                        # Exclude this incoming event once; ties follow registration order.
                        backlog = candidate.size if byte_pressure else len(candidate.queue)
                        if candidate is lane:
                            backlog -= size if byte_pressure else 1
                        if backlog > largest_size:
                            largest, largest_size = candidate, backlog
                    self._fail(largest)
            lane.wake.set()
            self.condition.notify_all()

    def finish(self, error: BaseException | None = None) -> None:
        with self.condition:
            self.ended = True
            if self.error is None:
                self.error = error
            for lane in self.lanes.values():
                lane.wake.set()
            self.condition.notify_all()

    def pop(self, lane: _LaneState) -> ResponsesServerEvent | None:
        # The caller holds the condition. No await occurs after dequeueing.
        if lane.failure is not None:
            raise lane.failure
        if lane.closed:
            raise EOFError("The WebSocket lane is detached")
        if lane.queue:
            event, size, control_error = lane.queue.popleft()
            lane.size -= size
            self.size -= size
            self.events -= 1
            # Unregistered named streams remain visible on the default lane,
            # but cannot change that lane's response or in-flight state.
            if _field(event, "stream_id") != lane.stream_id:
                return event
            if isinstance(control_error, _ControlErrors):
                lane.accumulator.add_control_error(control_error, event)
                return event
            if control_error and (
                lane.in_flight
                or lane.accumulator.state is not None
                or lane.accumulator.final is not None
                or lane.accumulator.error is not None
            ):
                return event
            try:
                lane.accumulator.add(event, size)
            except Exception as exc:
                lane.accumulator.error = exc
                lane.accumulator.state = None
            if _field(event, "type") == "response.created":
                lane.consumed_generation += 1
                lane.in_flight = True
            elif _field(event, "type") in {"response.completed", "response.failed", "response.incomplete", "error"}:
                lane.in_flight = lane.received_generation > lane.consumed_generation
            return event
        if self.ended:
            if self.error is not None:
                raise self.error
            raise EOFError("The WebSocket connection closed")
        return None

    def prepare(self, lane: _LaneState, create_buffer_ids: frozenset[str] | None, is_buffer_command: bool) -> None:
        with self.condition:
            if self.ended or lane.closed:
                raise RuntimeError("The WebSocket session or lane is not active")
            # A sender can observe the new socket before the reader calls reconnected().
            lane.reset_commands(self.connection._connection)
            if create_buffer_ids is not None:
                if lane.in_flight:
                    raise RuntimeError("Consume the current response before sending another create on this lane")
                lane.check_control_errors()
                # A steer from any lane can fail on the default lane. Until its
                # reply arrives a rejection could also belong to a new create.
                if lane.unanswered_steers:
                    raise RuntimeError("Wait for the steering reply before sending a default-lane create")
                lane.accumulator = _Accumulator(self.limits.max_response_bytes)
                lane.pending_buffer_ids = create_buffer_ids
                lane.buffer_commands_before_create = lane.pending_buffer_commands
                lane.in_flight = True
                lane.awaiting_terminal = True
            elif is_buffer_command:
                lane.check_control_errors()
                lane.pending_buffer_commands += 1
            else:
                # Steering is routed by parent ID. Unscoped failures arrive
                # on the default lane, regardless of which lane sent it.
                if self.default.closed:
                    raise RuntimeError("Restore the default lane before steering")
                self.default.reset_commands(self.connection._connection)
                self.default.check_control_errors()
                # Before a create's first reply its rejection is indistinguishable
                # from a steer failure, even if the create has no input buffers.
                if self.default.pending_buffer_ids is not None:
                    raise RuntimeError("Wait for the first default-lane create reply before steering")
                self.default.unanswered_steers += 1


class ResponsesWebSocketLane:
    """A routed view of one session. ``close`` detaches it without closing the socket.

    Use a single consumer per lane. Cancel a synchronous wait with ``recv(timeout=...)``;
    a timeout never consumes an event. Different lanes may be consumed concurrently.
    Overlapping writes on the same lane raise RuntimeError.
    Steering from any lane requires an active default lane to receive unscoped errors.
    While a default-lane error could belong to either a buffer command or a steer,
    wait for the remaining replies before sending default-lane commands or steering from any lane.
    """

    def __init__(self, session: ResponsesWebSocketSession, state: _LaneState) -> None:
        self._session = session
        self._state = state

    def send(self, event: ResponsesClientEvent | ResponsesClientEventParam) -> None:
        # Pin the transport before checking recovery so this write cannot migrate.
        connection = self._session.connection._connection
        self._session._check_send(self._state)
        with self._state.sending():
            # Reserve this lane through file I/O without locking the connection.
            command = _command(event, self._state.stream_id)
            data, create_buffer_ids, is_buffer_command = _serialize_command(
                maybe_transform(command, ResponsesClientEventParam)
            )
            with self._session.connection._connection_lock:
                if self._session.connection._is_reconnecting:
                    raise RuntimeError("The WebSocket connection is reconnecting; restore state before sending")
                if connection is not self._session.connection._connection:
                    raise RuntimeError("The WebSocket connection changed; restore state before sending")
                # Reserve the lane before recovery can publish a replacement socket.
                self._session._router.prepare(self._state, create_buffer_ids, is_buffer_command)
            # The legacy send_raw recovery queue can replay uncertain writes.
            # Send directly to this physical socket so lane requests never enter it.
            connection.send(data)

    def recv(self, *, timeout: float | None = None) -> ResponsesServerEvent:
        if self._session._thread is None:
            raise RuntimeError("Enter the WebSocket session before receiving events")
        deadline = None if timeout is None else time.monotonic() + timeout
        router = self._session._router
        with router.condition:
            while True:
                event = router.pop(self._state)
                if event is not None:
                    return event
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    raise TimeoutError("Timed out waiting for a Responses WebSocket event")
                router.condition.wait(remaining)

    def get_final_response(self, *, timeout: float | None = None) -> Response:
        """Consume this response's remaining events; failed/incomplete are final results."""
        deadline = None if timeout is None else time.monotonic() + timeout
        generation = self._state.consumed_generation
        while (
            self._state.accumulator.final is not None
            and self._state.consumed_generation == generation
            and self._state.received_generation > generation
        ):
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            self.recv(timeout=remaining)
        while self._state.accumulator.final is None:
            with self._session._router.condition:
                if self._state.failure is not None:
                    raise self._state.failure
                self._state.accumulator.raise_if_failed()
            remaining = None if deadline is None else max(0.0, deadline - time.monotonic())
            self.recv(timeout=remaining)
        with self._session._router.condition:
            if self._state.failure is not None:
                raise self._state.failure
            self._state.accumulator.raise_if_failed()
            return self._state.accumulator.final

    def close(self) -> None:
        self._session._router.detach(self._state)


class ResponsesWebSocketSession:
    """Own one existing connection and route its events with one background reader.

    Enter the session before sending. While active, consume events only through
    its lanes, not the connection's recv/iterator/dispatch_events. Closing the
    session closes its connection; closing a lane does not. Register lanes before
    sending requests. Events for unregistered lanes go to the default lane for
    inspection, without changing its response state. Every registered lane, including
    the default and closed lanes, reserves its ID and max_lanes slot until reconnect.
    Keep a lane open for sequential responses. Reconnect releases closed lanes;
    open lanes remain registered on the new socket.

    By default queue overflow closes the connection. ``isolate_lane_overflow=True``
    instead fails the affected lane and drops its later events. A failed default
    lane also loses later default/API controls; physical failures remain global.

    Recovery remains the existing connection's opt-in policy. Reconnecting a
    transport does not restore server-side response state or replay lane sends.
    """

    def __init__(
        self, connection: ResponsesConnection, *, limits: ResponsesWebSocketLimits, isolate_lane_overflow: bool = False
    ) -> None:
        self.connection = connection
        self._router = _Router(limits, connection, isolate_lane_overflow=isolate_lane_overflow)
        self._thread: threading.Thread | None = None
        self._closed = False
        self._owns_connection = False
        self.default = ResponsesWebSocketLane(self, self._router.default)

    def __enter__(self) -> Self:
        if self._thread is not None or self._closed:
            raise RuntimeError("A WebSocket session can only be entered once")
        _claim(self.connection)
        self._owns_connection = True
        self._thread = threading.Thread(target=self._read, name="responses-websocket", daemon=True)
        try:
            self._thread.start()
        except Exception:
            self._release_connection()
            self._thread = None
            raise
        return self

    def _release_connection(self) -> None:
        # The reader and close caller may both finish cleanup. Release only our claim.
        with _claim_lock:
            if self._owns_connection:
                _claimed.discard(self.connection)
                self._owns_connection = False

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        try:
            self.close()
        except Exception:
            if exc is None:
                raise

    def lane(self, stream_id: str | None = None) -> ResponsesWebSocketLane:
        lane = ResponsesWebSocketLane(self, self._router.register(stream_id))
        if stream_id is None:
            self.default = lane
        return lane

    def _check_send(self, lane: _LaneState) -> None:
        if self._thread is None or self._closed or self._router.ended or lane.closed:
            raise RuntimeError("The WebSocket session or lane is not active")
        if self.connection._is_reconnecting:
            raise RuntimeError("The WebSocket connection is reconnecting; restore state before sending")

    def _read(self) -> None:
        from websockets.exceptions import ConnectionClosed, ConnectionClosedOK

        try:
            while True:
                try:
                    data = self.connection.recv_bytes()
                except ConnectionClosed as exc:
                    if self.connection._reconnect(exc):
                        self._router.reconnected(self.connection._connection)
                        continue
                    unsent = self.connection._send_queue.drain()
                    if unsent:
                        raise WebSocketConnectionClosedError(
                            "WebSocket connection closed with unsent messages", unsent_messages=unsent
                        ) from exc
                    if isinstance(exc, ConnectionClosedOK):
                        break
                    raise
                self._router.dispatch(self.connection.parse_event(data), len(data))
                del data
        except Exception as exc:
            self._router.finish(exc)
            try:
                self.connection.close()
            except Exception:
                pass  # Preserve the original reader/overflow failure.
        finally:
            self._router.finish()
            if self._closed:
                self._release_connection()

    def close(self) -> None:
        if self._closed and (self._thread is None or not self._thread.is_alive()):
            return
        self._closed = True
        self._router.finish()
        if self._thread is None:
            return
        try:
            self.connection.close()
        finally:
            if self._thread is not threading.current_thread():
                self._thread.join(timeout=5)
                if self._thread.is_alive():
                    raise RuntimeError("The Responses WebSocket reader did not stop after close")
                self._release_connection()


class AsyncResponsesWebSocketLane:
    """An async routed lane. Canceling a recv/final-response wait never closes it.

    Overlapping writes on the same lane raise RuntimeError.
    Steering from any lane requires an active default lane to receive unscoped errors.
    While a default-lane error could belong to either a buffer command or a steer,
    wait for the remaining replies before sending default-lane commands or steering from any lane.
    """

    def __init__(self, session: AsyncResponsesWebSocketSession, state: _LaneState) -> None:
        self._session = session
        self._state = state

    async def send(self, event: ResponsesClientEvent | ResponsesClientEventParam) -> None:
        # Pin the transport before checking recovery so this write cannot migrate.
        connection = self._session.connection._connection
        self._session._check_send(self._state)
        with self._state.sending():
            command = _command(event, self._state.stream_id)
            data, create_buffer_ids, is_buffer_command = _serialize_command(
                await async_maybe_transform(command, ResponsesClientEventParam)
            )
            # A file read can yield while the lane closes or the socket is replaced.
            self._session._check_send(self._state)
            if connection is not self._session.connection._connection:
                raise RuntimeError("The WebSocket connection changed; restore state before sending")
            self._session._router.prepare(self._state, create_buffer_ids, is_buffer_command)
            # Bypass the legacy recovery queue, including a reconnect starting now.
            await connection.send(data)

    async def recv(self) -> ResponsesServerEvent:
        if self._session._task is None:
            raise RuntimeError("Enter the WebSocket session before receiving events")
        router = self._session._router
        while True:
            with router.condition:
                event = router.pop(self._state)
                if event is not None:
                    return event
                self._state.wake.clear()
            await self._state.wake.wait()

    async def get_final_response(self) -> Response:
        generation = self._state.consumed_generation
        while (
            self._state.accumulator.final is not None
            and self._state.consumed_generation == generation
            and self._state.received_generation > generation
        ):
            await self.recv()
        while self._state.accumulator.final is None:
            with self._session._router.condition:
                if self._state.failure is not None:
                    raise self._state.failure
                self._state.accumulator.raise_if_failed()
            await self.recv()
        with self._session._router.condition:
            if self._state.failure is not None:
                raise self._state.failure
            self._state.accumulator.raise_if_failed()
            return self._state.accumulator.final

    def close(self) -> None:
        self._session._router.detach(self._state)


class AsyncResponsesWebSocketSession:
    """Async counterpart of ResponsesWebSocketSession, owning the connection lifetime."""

    def __init__(
        self,
        connection: AsyncResponsesConnection,
        *,
        limits: ResponsesWebSocketLimits,
        isolate_lane_overflow: bool = False,
    ) -> None:
        self.connection = connection
        self._router = _Router(limits, connection, isolate_lane_overflow=isolate_lane_overflow)
        self._task: asyncio.Task[None] | None = None
        self._close_task: asyncio.Task[None] | None = None
        self._closed = False
        self.default = AsyncResponsesWebSocketLane(self, self._router.default)

    async def __aenter__(self) -> Self:
        if self._task is not None or self._closed:
            raise RuntimeError("A WebSocket session can only be entered once")
        _claim(self.connection)
        self._task = asyncio.create_task(self._read(), name="responses-websocket")
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        try:
            await self.close()
        except Exception:
            if exc is None:
                raise

    def lane(self, stream_id: str | None = None) -> AsyncResponsesWebSocketLane:
        lane = AsyncResponsesWebSocketLane(self, self._router.register(stream_id))
        if stream_id is None:
            self.default = lane
        return lane

    def _check_send(self, lane: _LaneState) -> None:
        if self._task is None or self._closed or self._router.ended or lane.closed:
            raise RuntimeError("The WebSocket session or lane is not active")
        if self.connection._is_reconnecting:
            raise RuntimeError("The WebSocket connection is reconnecting; restore state before sending")

    async def _read(self) -> None:
        from websockets.exceptions import ConnectionClosed, ConnectionClosedOK

        try:
            while True:
                try:
                    data = await self.connection.recv_bytes()
                except ConnectionClosed as exc:
                    if await self.connection._reconnect(exc):
                        self._router.reconnected(self.connection._connection)
                        continue
                    unsent = self.connection._send_queue.drain()
                    if unsent:
                        raise WebSocketConnectionClosedError(
                            "WebSocket connection closed with unsent messages", unsent_messages=unsent
                        ) from exc
                    if isinstance(exc, ConnectionClosedOK):
                        break
                    raise
                self._router.dispatch(self.connection.parse_event(data), len(data))
                del data
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self._router.finish(exc)
            try:
                await self.connection.close()
            except Exception:
                # Preserve the reader failure already delivered to every lane.
                pass
        finally:
            self._router.finish()

    async def close(self) -> None:
        if self._close_task is None:
            self._closed = True
            self._router.finish()
            if self._task is None:
                return
            self._close_task = asyncio.create_task(self._close(self._task), name="responses-websocket-close")
        # Cancellation stops this caller's wait, not cleanup or its ownership claim.
        await asyncio.shield(self._close_task)

    async def _close(self, reader: asyncio.Task[None]) -> None:
        try:
            reader.cancel()
            try:
                await reader
            except asyncio.CancelledError:
                # Cancellation is expected after stopping the reader above.
                pass
            await self.connection.close()
        finally:
            _release(self.connection)
