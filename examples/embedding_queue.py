"""Run python examples/embedding_queue.py offline without credentials.

Workers in this process share a queue. Supply pre-tokenized inputs for the selected
model. Keep each input and its tokens intact. Set the demo limits to match your
own budget. Request and token budgets are local to one runner.
Embeddings are replay-safe, but retries can still incur charges. This example
never changes models or pricing tiers. Completed jobs are never resubmitted.

Add --shared-billing to run two local processes with mock responses. The first
pauses after a confirmed denial. The second uses one paused job as a probe.
See SharedBilling for the limits of this local demonstration.
"""

from __future__ import annotations

import re
import sys
import json
import math
import time
import heapq
import random
import asyncio
import sqlite3
import argparse
import concurrent.futures
from bisect import insort, bisect_left
from pathlib import Path
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from functools import partial
from contextlib import closing, contextmanager
from collections import defaultdict
from dataclasses import field, replace, dataclass
from email.utils import parsedate_to_datetime
from collections.abc import Callable, Iterable, Generator

import anyio
import httpx2

from openai import AsyncOpenAI, OpenAIError, APIStatusError, CallFinishedEvent, _retry
from openai.types import CreateEmbeddingResponse
from openai._exceptions import SubjectTokenProviderError

# Embeddings request limits apply even when the local rate budget is higher.
MAX_INPUT_TOKENS = 8_192
MAX_INPUTS = 2_048
MAX_REQUEST_TOKENS = 300_000

_CONFIRMABLE_SCOPES = {
    "billing_not_active": "payer",
    "credit_balance_exhausted": "payer",
    "organization_spend_limit_exceeded": "organization",
    "project_spend_limit_exceeded": "project",
    "api_key_spend_limit_exceeded": "key",
}
BILLING_SCOPES = {**_CONFIRMABLE_SCOPES, "organization_usage_limit_exceeded": "organization"}


def _funding_help(code: str) -> str:
    confirm = "Confirm which organization pays for this request and which funding source it uses. "
    if code == "billing_not_active":
        return (
            confirm + "Select that organization and review payment details in Billing settings. "
            "If billing stays inactive, contact support at https://help.openai.com/en/articles/6614161-how-can-i-contact-support"
        )
    return (
        confirm + "If that balance is depleted, add credits in that organization's Billing settings. "
        "See https://developers.openai.com/api/docs/guides/rate-limits#handle-a-429-after-sdk-retries"
    )


def show_billing_notice(code: str) -> None:
    # Use fixed text. Keep profile aliases and server-provided details out of logs.
    if code == "api_key_spend_limit_exceeded":
        print("Paused key jobs. Review the key limit at https://platform.openai.com/api-keys")
    elif code == "project_spend_limit_exceeded":
        print("Paused project jobs. Select the project and review its limits at https://platform.openai.com/settings/")
    elif code == "organization_spend_limit_exceeded":
        print(
            "Paused organization jobs. Confirm which API organization this request used. "
            "Ask an owner of that organization to review its enforced spend limit. "
            "See https://developers.openai.com/api/docs/guides/spend-limits"
        )
    elif BILLING_SCOPES.get(code) == "payer":
        print("Paused jobs using this funding source in the API organization.", _funding_help(code))
    else:
        print(
            "Paused organization jobs. Select the API organization and review its limits at "
            "https://platform.openai.com/settings/organization/limits"
        )


@dataclass(frozen=True)
class Scope:
    kind: str
    name: str = field(repr=False)  # Local alias, never a credential.
    organization: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class Profile:
    # Configure the client for this organization, project and key. Reuse each
    # alias only for profiles that share that scope. Aliases never change routing.
    client: AsyncOpenAI = field(repr=False)
    organization: str = field(repr=False)
    project: str = field(repr=False)
    key: str = field(repr=False)
    # Share this alias only across projects with the same verified payer and funding source.
    # Omit if unsure. The API organization alone does not identify who pays.
    payer: str | None = field(default=None, repr=False)
    # Optional, independently verified organization name returned by the API.
    organization_name: str | None = field(default=None, repr=False)

    @property
    def scopes(self) -> tuple[Scope, ...]:
        scopes = (Scope("organization", self.organization), Scope("project", self.project), Scope("key", self.key))
        if self.payer and self.payer.strip():
            return (*scopes, Scope("payer", self.payer, self.organization))
        return scopes

    def _check_shared(self, client: AsyncOpenAI | None = None) -> None:
        client = self.client if client is None else client
        if (
            any(not s.name.strip() or s.name == client.api_key for s in self.scopes)
            or str(client.base_url) != "https://api.openai.com/v1/"
            or not client.api_key
            or (client.api_key, client.organization, client.project)
            != (self.client.api_key, self.client.organization, self.client.project)
            or client._provider is not None
            or client.workload_identity is not None
            or client._api_key_provider is not None
            or client._client.follow_redirects
            or client._client.auth is not None
            or any(client._client.event_hooks.values())
            or any(
                h.lower() in ("host", "authorization", "openai-project", "openai-organization")
                for h in (*client._custom_headers, *client._client.headers)
            )
        ):
            raise _NoSend("Use trusted aliases, a fixed OpenAI API key and no redirects or routing overrides")

    def _matches(self, response: httpx2.Response, *, endpoint: str = "embeddings") -> bool:
        request = response.request
        if (
            request.method != "POST"
            or str(request.url.copy_with(query=None)) != f"https://api.openai.com/v1/{endpoint}"
            or response.history
        ):
            return False
        # The SDK removes credentials from errors. Check successful probes against the fixed key.
        if response.is_success and request.headers.get("authorization") != f"Bearer {self.client.api_key}":
            return False
        return self._matches_scope(response, endpoint=endpoint)

    def _matches_scope(
        self, response: httpx2.Response, *, allow_defaults: bool = False, endpoint: str = "embeddings"
    ) -> bool:
        for name, expected, alias in (
            ("openai-organization", self.client.organization, self.organization),
            ("openai-project", self.client.project, self.project),
        ):
            sent = response.request.headers.get(name)
            # Local default headers must match an independently configured ID.
            if allow_defaults and expected is None and sent is not None and alias.strip():
                expected = alias
            identity = expected or alias
            if sent != expected:
                return False
            if response.headers.get(name, identity) == identity:
                continue
            if name != "openai-organization" or not self._matches_organization_name(response, endpoint):
                return False
        return True

    def _matches_organization_name(self, response: httpx2.Response, endpoint: str) -> bool:
        # The API can echo a name instead of the requested organization ID.
        # A name is not unique. Require both configured IDs and the exact project echo.
        org, project, name = self.client.organization, self.client.project, self.organization_name
        if (
            not org
            or not project
            or not name
            or not all(v.isprintable() and v == v.strip() for v in (org, project, name))
        ):
            return False
        request = response.request
        return (
            (response.is_success or response.status_code == 429)
            and not response.history
            and request.method == "POST"
            and str(request.url.copy_with(query=None)) == f"https://api.openai.com/v1/{endpoint}"
            and request.headers.get_list("openai-organization") == [org]
            and request.headers.get_list("openai-project") == [project]
            and response.headers.get_list("openai-organization") == [name]
            and response.headers.get_list("openai-project") == [project]
        )


@dataclass(frozen=True)
class BillingState:
    scope: Scope
    # Include parent aliases so a reused project or key name can't pause another tenant.
    path: tuple[str, ...] = field(repr=False)
    generation: int = 0
    code: str | None = None
    probed: bool = False

    @staticmethod
    def for_profile(profile: Profile) -> Iterable[BillingState]:
        aliases = (profile.organization, profile.project, profile.key)
        for depth, scope in enumerate(profile.scopes, 1):
            path = (profile.organization, scope.name) if scope.kind == "payer" else aliases[:depth]
            yield BillingState(scope, path)

    @property
    def _id(self) -> str:
        return json.dumps([self.scope.kind, *self.path])


@dataclass(frozen=True)
class Job:
    name: str
    inputs: list[list[int]]
    profile: Profile
    rate_scope: str  # Same project/model limit pool must use the same alias.

    @property
    def _id(self) -> str:
        return json.dumps([self.profile.organization, self.profile.project, self.profile.key, self.name])


@dataclass
class Budget:
    requests: int = 0
    tokens: int = 0
    reset_at: float = 0
    blocked_until: float = 0


@dataclass
class Result:
    state: str
    attempts: int = 0
    error: Exception | None = field(default=None, repr=False)
    scope: Scope | None = field(default=None, repr=False)
    output: CreateEmbeddingResponse | None = None
    billing: BillingState | None = field(default=None, repr=False)
    _claim: object | None = field(default=None, init=False, repr=False, compare=False)
    _billing_denial: tuple[SharedBilling, BillingState, str] | None = field(
        default=None, init=False, repr=False, compare=False
    )


def has_all_embeddings(body: object, count: int) -> bool:
    """Each input needs one usable vector. Results can arrive out of order."""
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, list):
        return False
    missing = set(range(count))
    for item in data:
        if not isinstance(item, dict):
            return False
        index, vector = item.get("index"), item.get("embedding")
        if type(index) is not int or index not in missing:
            return False
        if not isinstance(vector, list) or not vector:
            return False
        if not all(type(value) in (int, float) and math.isfinite(value) for value in vector):
            return False
        missing.remove(index)
    return not missing


def batches(inputs: list[list[int]], token_limit: int) -> list[list[list[int]]]:
    """Pack whole inputs; a single oversized input needs caller correction."""
    token_limit = min(token_limit, MAX_REQUEST_TOKENS)
    packed: list[list[list[int]]] = []
    current: list[list[int]] = []
    size = 0
    for tokens in inputs:
        if not tokens or len(tokens) > min(token_limit, MAX_INPUT_TOKENS):
            raise ValueError("An individual input is empty or exceeds the model limit or token budget")
        if len(current) == MAX_INPUTS or size + len(tokens) > token_limit:
            packed.append(current)
            current, size = [], 0
        current.append(tokens)
        size += len(tokens)
    if current:
        packed.append(current)
    return packed


def prepare_jobs(drafts: list[Job], token_limit: int) -> tuple[dict[str, list[Job]], dict[str, str]]:
    """Pack independent, unsent jobs. Return ordered parts and local errors by original name."""
    names = {draft.name for draft in drafts}
    if len(names) != len(drafts):
        raise ValueError("Job names must be unique")
    parts: dict[str, list[Job]] = {}
    blocked: dict[str, str] = {}
    for draft in drafts:
        try:
            packed = batches(draft.inputs, token_limit)
        except ValueError as error:
            blocked[draft.name] = str(error)
            continue
        if not packed:
            blocked[draft.name] = "A job needs at least one input"
            continue
        group = [replace(draft, inputs=packed[0])]
        number = 1
        for batch in packed[1:]:
            # Keep every original name available, including those of blocked jobs.
            while f"{draft.name}/{number}" in names:
                number += 1
            group.append(replace(draft, name=f"{draft.name}/{number}", inputs=batch))
            number += 1
        parts[draft.name] = group
    return parts, blocked


def throttle_veto(headers: httpx2.Headers) -> bool:
    """Don't replay a throttle with a stop or multiple retry directives."""
    directive = headers.get("x-should-retry", "")
    return directive.strip().lower() == "false" or "," in directive


def _numeric_delay(value: str) -> float | None:
    value = value.strip(" \t")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]*)?|\.[0-9]+", value):
        return None
    delay = float(value)
    # A digit-only wait that overflows to infinity exceeds every finite queue deadline.
    return delay if math.isfinite(delay) or value.isdigit() else None


def duration(value: str) -> float | None:
    """Parse Retry-After seconds/dates and compact reset hints such as 1m2s."""
    seconds = _numeric_delay(value)
    if seconds is None:
        try:
            date = parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            pass
        else:
            if date.tzinfo is None:
                # HTTP asctime dates omit the zone. Check the weekday and exact spelling before assuming UTC.
                canonical = time.asctime(date.timetuple())
                padded = f"{canonical[:8]}{date.day:02d}{canonical[10:]}"
                if len(canonical) != 24 or value.strip(" \t") not in (canonical, padded):
                    return None
                date = date.replace(tzinfo=timezone.utc)
            return max(0.0, (date - datetime.now(timezone.utc)).total_seconds())
        parts = re.fullmatch(
            r"(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?(?:(\d+(?:\.\d+)?)ms)?", value
        )
        if not parts or not any(parts.groups()):
            return None
        seconds = sum(float(n or 0) * scale for n, scale in zip(parts.groups(), (3600, 60, 1, 0.001), strict=True))
        if not math.isfinite(seconds):
            return None
    return seconds


def retry_after(headers: httpx2.Headers) -> float | None:
    milliseconds = _numeric_delay(headers.get("retry-after-ms", ""))
    if milliseconds is not None:
        return milliseconds / 1000
    return duration(headers.get("retry-after", ""))


class _Requeue(Exception):
    """Let this worker pick again before it charges an attempt."""


@dataclass(order=True)
class _Item:
    index: int  # Submission order across all pools.
    job: Job = field(compare=False)
    tokens: int = field(compare=False)
    group: int = field(compare=False)
    end: float | None = field(default=None, compare=False)
    queued: bool = field(default=False, compare=False)
    bypassed_by: tuple[int, float] | None = field(default=None, compare=False)
    skipped: _Item | None = field(default=None, compare=False, repr=False)
    waiting: asyncio.Event | None = field(default=None, compare=False)
    probe: BillingState | None = field(default=None, compare=False)
    dispatch: dict[Scope, BillingState] = field(default_factory=dict, compare=False)


class _NoSend(ValueError):
    pass


class SharedBilling:
    """Share billing pauses across local processes with QueueRunner(..., billing=SharedBilling(path)).

    Use a private file and a shared monotonic clock on one host during one boot.
    Keep the file, job names and routing fixed. Use nonsecret aliases from
    trusted configuration and a new key alias for each credential. If aliases
    differ from account IDs, set organization and project on the client. Use
    a trusted transport without retries, redirects or HTTP hooks.

    If the API returns an organization name, set Profile.organization_name only
    after independently verifying it for the client's organization and project
    IDs. Keep the name private. Reverify after a name, routing or funding change.
    A returned name never establishes who pays or which jobs share a scope.

    Only share Profile.payer across projects if you verified that they use
    the same payer and funding source. Omit it if unsure or if either can change.
    A funding denial then fails the job without pausing other jobs.
    For an automatic pause, use pause = result.billing. If a final funding
    or spend cap denial has no retry directive, take a snapshot of its scope.
    Independently verify the entire path and that the issue still affects
    every job in that scope. Only then call confirm_billing_issue(result,
    before=snapshot, code=...). It returns a pause or None.
    For a payer pause, pause.path contains the API organization and the
    verified payer. Keep these aliases private.
    Use show_billing_notice(pause.code) to show the fixed link again.
    Read snapshot(profile)[scope] before you independently verify a balance
    or limit change for that exact scope.
    Then pass the snapshot to confirm_change(). If it returns False, check
    again. Local generations cannot tell you how current a remote balance is.

    Without a verified change, run([job], probe=pause) allows
    one attempt on a paused job. Only a complete result lifts that pause.
    A failed or uncertain probe requires a verified change.

    Keep the original progress records and vectors. This file stores only
    admission records. Requeue only known rejections or unsent work. The same
    profile and job name retain the original deadline. A completed or uncertain
    send stays claimed even after funding. The claim uses the local names
    for the organization, project, key and job. Changing any of those names
    can let the same input run again. Check the original result before
    changing keys or retrying. A timeout or server error may follow a
    processed request. Reconcile these and lost replies separately.
    If the file fails, stop the workers and reconcile before you restart.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        with self._transaction() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS scopes (path TEXT PRIMARY KEY, generation INTEGER, code TEXT, probed INTEGER)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, deadline REAL, claimed INTEGER)")

    @contextmanager
    def _transaction(
        self, end: float | None = None, *, write: bool = True
    ) -> Generator[sqlite3.Connection, None, None]:
        # Keep transactions short. Never hold a database lock while awaiting a request.
        # Allow SQLite's normal busy timeout to record replies even after the job deadline.
        timeout = 5.0
        if end is not None:
            # A busy deadline read yields to other jobs. Writes still acquire the lock atomically.
            timeout = max(0.0, min(1.0, end - asyncio.get_running_loop().time())) if write else 0.0
        with closing(sqlite3.connect(self.path, timeout=timeout)) as db, db:
            if write:
                db.execute("BEGIN IMMEDIATE")
                if end is not None:
                    # Only extend acquisition. Keep the commit wait short and within the job's deadline.
                    remaining = max(0.0, min(0.25, end - asyncio.get_running_loop().time()))
                    db.execute(f"PRAGMA busy_timeout = {int(remaining * 1000)}")
            yield db

    @staticmethod
    def _read(db: sqlite3.Connection, profile: Profile) -> dict[Scope, BillingState]:
        states = {}
        for state in BillingState.for_profile(profile):
            row = db.execute("SELECT generation, code, probed FROM scopes WHERE path = ?", (state._id,)).fetchone()
            states[state.scope] = BillingState(state.scope, state.path, *row) if row else state
        return states

    def snapshot(self, profile: Profile) -> dict[Scope, BillingState]:
        """Take a snapshot before independently verifying a billing issue or change."""
        profile._check_shared()
        with self._transaction() as db:
            return self._read(db, profile)

    def _change(self, before: BillingState, code: str | None) -> BillingState | None:
        # Never delete a generation, even when funding arrived before the first denial.
        # Another denial during a probe leaves the probe spent.
        after = replace(before, generation=before.generation + 1, code=code, probed=bool(code and before.code))
        path = before._id
        with self._transaction() as db:
            if before.generation == 0:
                db.execute("INSERT OR IGNORE INTO scopes VALUES (?, 0, NULL, 0)", (path,))
            changed = db.execute(
                "UPDATE scopes SET generation = ?, code = ?, probed = ? WHERE path = ? AND generation = ?",
                (after.generation, code, after.probed, path, before.generation),
            )
            return after if changed.rowcount else None

    def confirm_change(self, before: BillingState) -> bool:
        """Call only after verifying a balance or cap change for this scope. False means verify again."""
        return self._change(before, None) is not None

    def confirm_billing_issue(self, result: Result, *, before: BillingState, code: str) -> BillingState | None:
        """Pause only after verifying that this issue still affects every job under before.path."""
        if result.state != "failed" or result._billing_denial is None:
            return None
        store, dispatched, denied = result._billing_denial
        if store is not self or before != dispatched or code != denied:
            return None
        # A change recorded since dispatch must win over a late confirmation.
        pause = self._change(dispatched, code)
        if pause:
            show_billing_notice(code)
        return pause

    def _deadline(self, job: Job, end: float, *, start: bool) -> float:
        with self._transaction(end, write=start) as db:
            if start:
                db.execute("INSERT OR IGNORE INTO jobs VALUES (?, ?, 0)", (job._id, end))
            row = db.execute("SELECT deadline FROM jobs WHERE id = ?", (job._id,)).fetchone()
            return min(end, row[0]) if row else end

    async def _resume_deadline(self, job: Job, end: float) -> float:
        loop = asyncio.get_running_loop()
        until = min(end, loop.time() + 1.0)
        while True:
            try:
                return self._deadline(job, end, start=False)
            except sqlite3.OperationalError as error:
                # Python 3.10 exposes only the message. Never retry a write or a different error.
                if getattr(error, "sqlite_errorname", str(error)) not in ("SQLITE_BUSY", "database is locked"):
                    raise
                await asyncio.sleep(max(0.0, min(0.010, until - loop.time())))
                if loop.time() >= until:
                    raise

    def _rejected(self, job: Job, unsent_probe: BillingState | None = None) -> None:
        with self._transaction() as db:
            db.execute("UPDATE jobs SET claimed = 0 WHERE id = ?", (job._id,))
            if unsent_probe is not None:
                db.execute(
                    "UPDATE scopes SET probed = 0 WHERE path = ? AND generation = ?",
                    (unsent_probe._id, unsent_probe.generation),
                )

    def _admit(self, item: _Item, end: float, *, ready: bool) -> Scope | None:
        with self._transaction(end) as db:
            if db.execute("SELECT claimed FROM jobs WHERE id = ?", (item.job._id,)).fetchone()[0]:
                raise _NoSend("Job already dispatched. Check the original outcome before taking further action.")
            states = self._read(db, item.job.profile)
            for state in states.values():
                if state.code and (state != item.probe or state.probed):
                    item.dispatch = states
                    return state.scope
            if item.probe and states.get(item.probe.scope) != item.probe:
                raise _NoSend("The probe no longer matches the current pause")
            if ready:
                if asyncio.get_running_loop().time() >= end:
                    raise asyncio.TimeoutError("Queue deadline exceeded")
                # A crash or lost reply leaves this job claimed. Never replay it on funding.
                db.execute("UPDATE jobs SET claimed = 1 WHERE id = ?", (item.job._id,))
                if item.probe:
                    db.execute("UPDATE scopes SET probed = 1 WHERE path = ?", (item.probe._id,))
                item.dispatch = states
        if ready and asyncio.get_running_loop().time() >= end:
            # The commit itself can outlast the job. The SDK has not been called.
            self._rejected(item.job, item.probe)
            raise asyncio.TimeoutError("Queue deadline exceeded")
        return None


@dataclass
class _Slot:
    """A peer freed one worker early by running ahead of an older job."""

    peer: int | None
    overlap: float
    released: asyncio.Event = field(default_factory=asyncio.Event)


class _Pool:
    """Only the oldest pending job on each key competes for spare tokens."""

    def __init__(self) -> None:
        self.active = 0
        self.bypassed: dict[int, _Slot] = {}
        self.sleepers: dict[int, list[_Item]] = defaultdict(list)
        self.by_key: dict[str, list[_Item]] = defaultdict(list)
        self.groups: dict[int, list[tuple[int, _Item]]] = {}

    def earlier_waiter(self, item: _Item, available: int) -> _Item | None:
        if not available:
            # Jobs of the same size can share one timer. Smaller jobs may fit sooner.
            group = self.sleepers.get(item.tokens, [])
            position = bisect_left(group, item)
            return group[position - 1] if position else None
        # Jitter can wake a newer job first. Consider only the oldest waiter of each size that fits.
        oldest = min((group[0] for cost, group in self.sleepers.items() if cost <= available), default=item)
        return oldest if oldest < item else None

    def update(self, item: _Item, *, queued: bool) -> None:
        # Keep groups in submission order even when a key has several pending jobs.
        self.groups.setdefault(item.group, [])
        key = item.job.profile.key
        queue = self.by_key[key]
        previous = queue[0] if queue else None
        if queued:
            heapq.heappush(queue, item)
        else:
            heapq.heappop(queue)
        item.queued = queued
        # A retry can replace the first pending job on this key.
        head = queue[0] if queue else None
        if previous is head:
            return
        if previous:
            self.groups[previous.group].remove((previous.tokens, previous))
        if head:
            insort(self.groups[head.group], (head.tokens, head))
        else:
            del self.by_key[key]

    def first(self, tokens: int = MAX_REQUEST_TOKENS, *, exclude: str | None = None) -> _Item | None:
        for group in self.groups.values():
            # The cheapest job tells us if we can skip the entire group.
            if group and group[0][0] <= tokens:
                ready = (item for cost, item in group if cost <= tokens and item.job.profile.key != exclude)
                if item := min(ready, default=None):
                    return item
        return None


@dataclass
class QueueRunner:
    model: str
    request_limit: int = 10
    token_limit: int = 100
    window: float = 1
    max_attempts: int = 3
    deadline: float = 5
    budgets: dict[str, Budget] = field(default_factory=dict)
    paused: dict[Scope, str] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    billing: SharedBilling | None = None
    _unsettled: dict[object, tuple[Scope, ...]] = field(default_factory=dict, init=False, repr=False)
    _recheck: dict[str, tuple[int, dict[_Pool, asyncio.Event]]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )
    _waiting: dict[asyncio.Future[None], tuple[_Pool, _Item, dict[str, _Pool], Callable[[float], None]]] = field(
        default_factory=dict, init=False, repr=False, compare=False
    )

    def resume_after_billing_change(self, scope: Scope, *, reconciled: Iterable[Result] = ()) -> None:
        """Confirm the billing change first. Pass only unknown results independently reconciled by the operator."""
        if self.billing is not None:
            raise ValueError("Use SharedBilling.confirm_change with the verified scope and generation")
        for result in reconciled:
            if result._claim is not None and scope in self._unsettled.get(result._claim, ()):
                del self._unsettled[result._claim]
        if any(scope in scopes for scopes in self._unsettled.values()):
            raise RuntimeError("Wait for matching sends to finish and reconcile unknown outcomes before resuming")
        self.paused.pop(scope, None)

    def _capacity_wait(self, job: Job, tokens: int, now: float) -> float:
        budget = self.budgets.get(job.rate_scope)
        if budget is None:
            return 0.0
        wait = max(0.0, budget.blocked_until - now)
        if budget.requests >= self.request_limit or budget.tokens + tokens > self.token_limit:
            wait = max(wait, budget.reset_at - now)
        return wait

    def _ready_peer(self, pool: _Pool, job: Job, now: float) -> _Item | None:
        # Request limits and server cooldowns affect every key in the pool.
        if self._capacity_wait(job, 1, now):
            return None
        remaining = self.token_limit - self.budgets[job.rate_scope].tokens
        return pool.first(remaining, exclude=job.profile.key)

    def _wake_smaller(self, rate_scope: str, remaining: int) -> None:
        # A charge can change the order only if an older job no longer fits.
        if pending := self._recheck.get(rate_scope):
            largest, events = pending
            if remaining < largest:
                del self._recheck[rate_scope]
                for event in events.values():
                    event.set()

    def _turn(self, pool: _Pool, item: _Item, available: int) -> asyncio.Event | None:
        earlier = pool.earlier_waiter(item, available)
        if earlier is None:
            return None
        if earlier.tokens <= item.tokens:
            return earlier.waiting
        # Concurrent runs share the budget. Track the largest job holding up smaller ones.
        scope = item.job.rate_scope
        largest, events = self._recheck.get(scope, (0, {}))
        self._recheck[scope] = max(largest, earlier.tokens), events
        return events.setdefault(pool, asyncio.Event())

    async def reserve(
        self, job: Job, tokens: int, end: float, *, waiter: asyncio.Future[None] | None = None
    ) -> Scope | None:
        queued = self._waiting.get(waiter) if waiter is not None else None
        while True:
            turn = None
            async with self.lock:
                if waiter is not None and waiter.cancelled():
                    raise asyncio.CancelledError
                if scope := next((s for s in job.profile.scopes if s in self.paused), None):
                    return scope
                now = asyncio.get_running_loop().time()
                if now >= end:
                    raise asyncio.TimeoutError("Queue deadline exceeded")
                budget = self.budgets.setdefault(job.rate_scope, Budget())
                if queued is not None:
                    pool, item, pools, shorten_deadline = queued
                    wait = self._capacity_wait(job, tokens, now)
                    if wait:
                        # After losing a refill, reconsider other pools before sleeping again.
                        if item.waiting is not None and any(p is not pool for p in pools.values()):
                            raise _Requeue
                        first = pool.first()
                        # Another worker may have spent the spare tokens. Put this job back behind older work.
                        if first and first < item:
                            raise _Requeue
                    saved_at = now
                    if self.billing is not None and item.end is None:
                        # A speculative pickup above must not start a durable deadline.
                        original = self.billing._deadline(job, end, start=True)
                        saved_at = asyncio.get_running_loop().time()
                        if saved_at >= original:
                            raise asyncio.TimeoutError("Queue deadline exceeded")
                        if original < end:
                            end = original
                            shorten_deadline(end)
                        # Keep our turn if capacity refilled. Otherwise count the write against the wait below.
                        if wait and not self._capacity_wait(job, tokens, saved_at):
                            wait = 0.0
                            now = saved_at
                    if wait:
                        item.end = end
                        # A funded peer may fit when the cooldown ends, before our refill.
                        peer_at = max(saved_at, budget.blocked_until) if self.billing is not None else now
                        if first and self._ready_peer(pool, job, peer_at):
                            if peer_at <= saved_at:
                                raise _Requeue
                            wait = peer_at - now
                    if pool.sleepers:
                        used = budget.tokens if now < budget.reset_at else 0
                        turn = self._turn(pool, item, 0 if wait else self.token_limit - used)
                    if (wait or turn) and item.waiting is None:
                        item.end = end
                        item.waiting = asyncio.Event()
                        insort(pool.sleepers[tokens], item)
                    if self.billing is not None:
                        if scope := self.billing._admit(item, end, ready=not wait and turn is None):
                            return scope
                        admitted_at = asyncio.get_running_loop().time()
                        if wait:
                            wait -= admitted_at - now
                            if wait <= 0:
                                continue  # Capacity refilled during the lock wait. Claim the send first.
                        else:
                            # Only a ready send can start a window that elapsed during admission.
                            now = admitted_at
                if turn is None:
                    if now >= budget.reset_at:
                        budget.requests, budget.tokens = 0, 0
                        budget.reset_at = now + self.window
                    if queued is None:
                        # Direct callers bypass run()'s size check. Validate against the refreshed budget.
                        wait = self._capacity_wait(job, tokens, now)
                    if not wait:
                        budget.requests += 1
                        budget.tokens += tokens
                        self._wake_smaller(job.rate_scope, self.token_limit - budget.tokens)
                        return None
            if turn is None:
                wait += random.uniform(0, 0.01)
            if asyncio.get_running_loop().time() + wait >= end:
                raise asyncio.TimeoutError("Queue deadline precedes next available capacity")
            if turn is not None:
                await turn.wait()
            else:
                await asyncio.sleep(wait)

    async def _attempt(self, item: _Item, progress: dict[str, Result], pool: _Pool, pools: dict[str, _Pool]) -> Result:
        loop = asyncio.get_running_loop()
        # Bound each admission check. A speculative pickup alone does not start the job's deadline.
        end = item.end if item.end is not None else loop.time() + self.deadline
        job, tokens = item.job, item.tokens
        if self.billing is not None and item.end is None:
            # Waiting for the runner lock counts against a resumed job's saved deadline.
            end = await self.billing._resume_deadline(job, end)
        item.dispatch.clear()
        previous = progress[job.name]
        attempts = previous.attempts
        last_error = previous.error

        def settle(waiter: asyncio.Future[None], _request: object = None) -> None:
            if not waiter.done():
                waiter.set_result(None)

        def shorten_deadline(original: float) -> None:
            # Restore a resumed job's timer without giving its turn to a younger job.
            nonlocal end, timer
            end = original
            timer.cancel()
            timer = loop.call_at(end, settle, waiter)

        def rejection(error: APIStatusError) -> Result:
            billing = error.status_code == 429 and str(error.code) in _CONFIRMABLE_SCOPES
            kind = BILLING_SCOPES.get(str(error.code))
            if error.status_code == 429 and kind is not None:
                # A nested billing error can hide evidence that the request was processed.
                try:
                    body = error.response.json()
                except ValueError:
                    body = None
                expected = "billing_not_active" if error.code == "billing_not_active" else "insufficient_quota"
                if (
                    not isinstance(body, dict)
                    or body.get("data") is not None
                    or body.get("usage") is not None
                    or (billing and error.type not in (None, expected))
                ):
                    pending.error = error
                    return pending
            if error.status_code == 429 and error.code == "rate_limit_exceeded":
                # error.body can omit vectors or usage outside the nested error.
                # Leave ambiguous sends claimed and don't delay other jobs.
                try:
                    body = error.response.json()
                except ValueError:
                    body = None
                if (
                    not isinstance(body, dict)
                    or error.type == "insufficient_quota"
                    or body.get("data") is not None
                    or body.get("usage") is not None
                ):
                    pending.error = error
                    return pending
                if throttle_veto(error.response.headers):
                    # Stop this job, but share any server wait with its peers.
                    pace_pool(error, vetoed=True)
                    return Result("failed", attempts, error)
            headers = error.response.headers
            stop = headers.get("x-should-retry") == "false"
            scope = next((s for s in job.profile.scopes if s.kind == kind), None)
            # Trust this signal only from your configured OpenAI endpoint.
            # A code/type alone, especially insufficient_quota, is ambiguous.
            if error.status_code == 429 and stop and kind is not None:
                matches = (
                    job.profile._matches(error.response)
                    if self.billing is not None
                    else job.profile._matches_scope(error.response, allow_defaults=True)
                )
                # The next send from a supplier can use a different key or project.
                if not matches or (billing and job.profile.client._api_key_provider is not None):
                    return Result("failed", attempts, error)
                if scope is None:
                    print("Payer unverified. No jobs paused.", _funding_help(str(error.code)))
                    return Result("failed", attempts, error)
                if self.billing is not None:
                    progress[job.name] = Result("failed", attempts, error)
                    before = item.dispatch[scope]
                    paused = self.billing._change(before, str(error.code))
                    if paused is None:
                        # A peer may have recorded the same denial. Never cross a billing change.
                        paused = self.billing.snapshot(job.profile)[scope]
                        if paused.generation != before.generation + 1 or paused.code != error.code:
                            return progress[job.name]
                    elif before.code != error.code:
                        show_billing_notice(str(error.code))
                    return Result("paused", attempts, error, scope, billing=paused)
                if scope not in self.paused:
                    self.paused[scope] = str(error.code)
                    show_billing_notice(str(error.code))
                return Result("paused", attempts, error, scope)
            if stop or error.status_code not in (429, 503):
                return Result("failed", attempts, error)
            retry_at = pace_pool(error)
            terminal = item.probe is not None or retry_at >= end or attempts == self.max_attempts
            result = Result("failed" if terminal else "deferred", attempts, error)
            if (
                self.billing is not None
                and billing
                and scope is not None
                and (item.probe is None or item.probe.scope != scope)
                and not any(h in headers for h in ("x-should-retry", "retry-after", "retry-after-ms"))
                and job.profile._matches(error.response)
            ):
                result._billing_denial = (self.billing, item.dispatch[scope], str(error.code))
            return result

        def pace_pool(error: APIStatusError, *, require_retry_after: bool = False, vetoed: bool = False) -> float:
            headers = error.response.headers
            delay = retry_after(headers)
            if require_retry_after and (delay is None or delay <= 0):
                return loop.time()
            hinted = delay is not None
            if delay is None:
                # A retry can fit before the entire pool refills. Use reset times only as a fallback.
                delay = 0 if vetoed else 0.05 * 2 ** (attempts - 1)
                for limit in ("requests", "tokens", "project-requests", "project-tokens"):
                    reset = duration(headers.get(f"x-ratelimit-reset-{limit}", ""))
                    if reset is not None:
                        hinted = True
                        delay = max(delay, reset)
            if vetoed and not delay:
                return loop.time()
            delay += random.uniform(0, 0.01)
            now = loop.time()
            # Share the cooldown, even when another worker owns the next job.
            budget = self.budgets[job.rate_scope]
            budget.blocked_until = max(budget.blocked_until, now + delay)
            # Don't open a new window during a server cooldown. For a local
            # backoff, keep a refill that was already due when the reply arrived.
            if hinted or now < budget.reset_at:
                budget.reset_at = max(budget.reset_at, budget.blocked_until)
            return now + delay

        async def send(claim: object, pending: Result, waiter: asyncio.Future[None]) -> Result:
            nonlocal attempts, last_error
            # The event loop can start this task after a pause or deadline. Admit and charge here.
            # Capture the SDK result without waiting on telemetry. The queue must
            # record the response and any billing pause before the next await.
            events: list[CallFinishedEvent] = []
            observer = job.profile.client._on_call_finished
            client = job.profile.client.with_options(max_retries=0, on_call_finished=events.append)
            if self.billing is not None:
                # Client copies can pick up new headers or routing from the environment.
                job.profile._check_shared(client)
            # Only queued calls can yield their worker. Direct reserve() calls still wait.
            self._waiting[waiter] = pool, item, pools, shorten_deadline
            try:
                scope = await self.reserve(job, tokens, end, waiter=waiter)
            finally:
                del self._waiting[waiter]
                # A pause, cancellation or override can release followers in this run without a charge.
                if pending_turns := self._recheck.get(job.rate_scope):
                    _, turns = pending_turns
                    if turn := turns.pop(pool, None):
                        turn.set()
                    if not turns:
                        del self._recheck[job.rate_scope]
                if item.waiting is not None:
                    pool.sleepers[tokens].remove(item)
                    if not pool.sleepers[tokens]:
                        del pool.sleepers[tokens]
                    item.waiting.set()
                    item.waiting = None
            if scope is not None:
                return Result("paused", attempts, last_error, scope, billing=item.dispatch.get(scope))
            if self.billing is not None and not item.dispatch:
                raise _NoSend("Shared billing requires the queue's reservation check")
            # A speculative selection can lose its tokens. Record only an admitted peer.
            skipped = item.skipped
            if skipped is not None and skipped.queued:
                skipped.bypassed_by = item.index, loop.time()
            item.end = end
            attempts += 1
            self._unsettled[claim] = job.profile.scopes
            progress[job.name] = pending
            try:
                response = await client.embeddings.with_raw_response.create(
                    model=self.model, input=job.inputs, encoding_format="float"
                )
            except (asyncio.CancelledError, concurrent.futures.CancelledError):
                if events and events[0].attempts_sent == 0:
                    progress[job.name] = previous
                    if self.billing is not None:
                        self.billing._rejected(job, item.probe)
                raise
            except Exception as error:
                # A key supplier can raise its own HTTP error. Only the final
                # embedding response can pause this account or schedule a retry.
                event = events[0] if events else None
                if isinstance(error, SubjectTokenProviderError) or (event is not None and event.attempts_sent == 0):
                    progress[job.name] = Result("failed", attempts, error)
                elif isinstance(error, APIStatusError) and event is not None and event.status_code == error.status_code:
                    last_error = error
                    if self.billing is not None and (error.status_code == 408 or 500 <= error.status_code < 600):
                        pending.error = error
                        # Keep this send claimed. A matching 503 can still ask other jobs to wait.
                        if error.status_code == 503 and job.profile._matches(error.response):
                            pace_pool(error, require_retry_after=True)
                    else:
                        progress[job.name] = rejection(error)
                else:
                    raise
                if self.billing is not None and progress[job.name] is not pending:
                    unsent = event is not None and event.attempts_sent == 0
                    self.billing._rejected(job, item.probe if unsent else None)
            else:
                try:
                    if self.billing is not None and not job.profile._matches(response.http_response):
                        raise ValueError("The response does not match the configured embedding request")
                    # Check the JSON before parsing can turn a boolean into a float.
                    if not has_all_embeddings(response.http_response.json(), len(job.inputs)):
                        raise ValueError("Expected one nonempty vector of finite numbers per input index")
                    output = response.parse()
                except (ValueError, OverflowError, OpenAIError) as error:
                    # The service may have processed the batch. Keep the original unknown result for reconciliation.
                    pending.error = error
                else:
                    progress[job.name] = Result("completed", attempts, output=output)
                    if self.billing is not None and item.probe:
                        self.billing._change(item.probe, None)
            finally:
                # Do not let a telemetry timeout mask a failed billing write.
                if events and observer is not None and not isinstance(sys.exc_info()[1], sqlite3.Error):
                    # During cancellation cleanup the timer can no longer interrupt a slow observer.
                    with anyio.move_on_after(0 if waiter.done() else None):
                        await _retry.notify_async(observer, events[0])
            return progress[job.name]

        def failed(error: Exception) -> Result:
            result = Result("failed", attempts, last_error or error)
            last = progress[job.name]
            # Keep the original dispatch snapshot if the deadline prevented another send.
            if isinstance(error, asyncio.TimeoutError) and last.state == "deferred" and last.error is result.error:
                result._billing_denial = last._billing_denial
            return result

        if loop.time() >= end:
            return failed(asyncio.TimeoutError("Queue deadline exceeded"))
        claim = object()
        pending = Result("unknown", attempts + 1)
        try:
            # Cancelling run() cancels this waiter before the worker gets another turn.
            # Check it at admission, even when a capacity wait has just ended.
            waiter: asyncio.Future[None] = loop.create_future()
            timer = loop.call_at(end, settle, waiter)
            request = asyncio.create_task(send(claim, pending, waiter))
            request.add_done_callback(partial(settle, waiter))
            try:
                await waiter
                if not request.done():
                    raise asyncio.TimeoutError("Queue deadline exceeded")
                return request.result()
            finally:
                timer.cancel()
                request.cancel()
                (settled,) = await asyncio.gather(request, return_exceptions=True)
                # A transport can return a denial during deadline cleanup.
                if isinstance(settled, sqlite3.Error):
                    raise settled
        except (OpenAIError, asyncio.TimeoutError, _NoSend) as error:
            if progress[job.name] is not pending:
                # A transport can still return a response during timeout cleanup.
                if progress[job.name].state in ("completed", "paused", "failed"):
                    return progress[job.name]
                return failed(error)
            # Keep a conflicting throttle received during deadline cleanup.
            if not isinstance(pending.error, APIStatusError) or pending.error.status_code != 429:
                pending.error = error
            return pending
        finally:
            if progress[job.name] is pending and self.billing is None:
                # A live request cannot be reconciled. Expose its claim only once it ends uncertain.
                pending._claim = claim
            else:
                self._unsettled.pop(claim, None)

    async def run(
        self,
        jobs: list[Job],
        workers: int = 3,
        *,
        progress: dict[str, Result] | None = None,
        probe: BillingState | None = None,
    ) -> dict[str, Result]:
        """Keep progress after cancellation; reconcile unknown outcomes before replay.

        If you may cancel and reuse this runner, pass a fresh progress dictionary
        and keep it. You need its original unknown results to reconcile those
        sends before resuming a billing pause. Completed outputs stay available,
        active sends remain unknown, and work that never started stays unsent.
        A deferred result retains a known rejection during its retry wait.
        Fix billing before resuming paused work. Never replay unknown outcomes.
        Use result.scope to select the affected account in a private UI.
        Never print scope aliases or raw exceptions.
        """
        if progress is not None and progress:
            raise ValueError("Use a fresh empty progress dictionary")
        if probe is not None and (self.billing is None or not probe.code or len(jobs) != 1):
            raise ValueError("Probe one job for a shared billing pause")
        if self.billing is not None and not math.isfinite(self.deadline):
            raise ValueError("Set a finite deadline for shared jobs")
        if workers < 1 or self.max_attempts < 1 or self.request_limit < 1 or self.token_limit < 1 or self.window <= 0:
            raise ValueError("Workers, attempts and capacity settings must be positive")
        if len({job.name for job in jobs}) != len(jobs):
            raise ValueError("Job names must be unique; do not enqueue duplicate submissions")
        # Check the whole submission before a worker can complete a job.
        pools: dict[str, _Pool] = defaultdict(_Pool)
        # With roughly as many groups as jobs per group, a search can skip most of the queue.
        width = max(1, math.isqrt(len(jobs)))
        order: list[_Item] = []
        for index, job in enumerate(jobs):
            if self.billing is not None:
                job.profile._check_shared()
                if job.name == job.profile.client.api_key:
                    raise ValueError("Keep credentials out of job names")
            tokens = sum(map(len, job.inputs))
            if (
                not 0 < len(job.inputs) <= MAX_INPUTS
                or any(not 0 < len(item) <= MAX_INPUT_TOKENS for item in job.inputs)
                or tokens > min(self.token_limit, MAX_REQUEST_TOKENS)
            ):
                raise ValueError("Split whole inputs with batches() before enqueueing")
            item = _Item(index, job, tokens, index // width, probe=probe)
            pools[job.rate_scope].update(item, queued=True)
            order.append(item)
        results: dict[str, Result] = progress if progress is not None else {}
        results.update((job.name, Result("unsent")) for job in jobs)

        front = 0
        loop = asyncio.get_running_loop()

        def select() -> tuple[_Pool, _Item, _Item | None]:
            nonlocal front
            now = loop.time()

            def priority(pool: _Pool) -> tuple[float, int, _Item, _Item | None]:
                item = pool.first()
                assert item is not None
                wait = self._capacity_wait(item.job, item.tokens, now)
                # Keep the oldest job's place unless another key can send now.
                if wait and (peer := self._ready_peer(pool, item.job, now)):
                    return 0.0, pool.active, peer, item
                return wait, pool.active, item, None

            # A ready, idle pool at the front wins without scanning every independent pool.
            while not order[front].queued:
                front += 1
            item = order[front]
            pool = pools[item.job.rate_scope]
            skipped = None
            if (pool.active and len(pools) > 1) or self._capacity_wait(item.job, item.tokens, now):
                _, _, item, skipped = min(map(priority, pools.values()))
                pool = pools[item.job.rate_scope]
            return pool, item, skipped

        def take(pool: _Pool, item: _Item, skipped: _Item | None) -> tuple[_Pool, _Item]:
            item.skipped = skipped
            if skipped is not None:
                # A worker was available again. Only the next admitted peer can displace this job.
                skipped.bypassed_by = None
            pool.update(item, queued=False)
            if not pool.by_key:
                del pools[item.job.rate_scope]
            pool.active += 1
            return pool, item

        async def wait_for_slot(pool: _Pool, item: _Item, previous: int | None, available_since: float) -> bool:
            if previous is None or item.end is not None:
                return False
            # A blocked successor can stay queued for at most the time this worker gained.
            # Stop waiting as soon as the older job finishes or the successor can send.
            for older, slot in pool.bypassed.items():
                if older >= item.index or slot.peer not in (None, previous):
                    continue
                slot.peer = previous
                now = loop.time()
                remaining = available_since + slot.overlap - now
                if remaining <= 0:
                    continue
                wait = self._capacity_wait(item.job, item.tokens, now)
                budget = self.budgets[item.job.rate_scope]
                used = budget.tokens if wait < budget.reset_at - now else 0
                turn = self._turn(pool, item, self.token_limit - used)
                if turn is None:
                    if not wait:
                        return False
                    remaining = min(remaining, wait + random.uniform(0, 0.01))
                with anyio.move_on_after(remaining):
                    await (turn or slot.released).wait()
                return True
            return False

        async def worker() -> None:
            nonlocal front
            previous: int | None = None
            available_since = loop.time()
            next_job = None
            while pools or next_job:
                if next_job is not None:
                    pool, item = next_job
                    next_job = None
                else:
                    pool, item, skipped = select()
                    if pool.bypassed and await wait_for_slot(pool, item, previous, available_since):
                        continue
                    take(pool, item, skipped)
                if item.bypassed_by is not None:
                    peer_index, since = item.bypassed_by
                    item.bypassed_by = None
                    # A speculative requeue leaves the worker available. Only a busy worker
                    # can delay the older job. If the peer itself finished first, the next
                    # free worker would have run it.
                    if previous is not None and available_since > since:
                        owner = peer_index if previous != peer_index else None
                        pool.bypassed.setdefault(item.index, _Slot(owner, available_since - since))
                job = item.job
                try:
                    result = await self._attempt(item, results, pool, pools)
                except _Requeue:
                    # Pick ready work before restoring this job at the front of its key.
                    if self._ready_peer(pool, job, loop.time()):
                        next_pool, peer, skipped = select()
                        if item.end is not None and next_pool is pool and item < peer:
                            skipped = item
                        next_job = take(next_pool, peer, skipped)
                else:
                    if item.end is not None:
                        previous = item.index
                        available_since = loop.time()
                    if held := pool.bypassed.pop(item.index, None):
                        held.released.set()
                    results[job.name] = result
                    if result.state != "deferred":
                        continue
                finally:
                    pool.active -= 1
                pool.update(item, queued=True)
                pools[job.rate_scope] = pool
                front = min(front, item.index)

        tasks = [asyncio.create_task(worker()) for _ in range(workers)]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        # Paused results remain with the caller. Resume and requeue only those jobs
        # after billing changes; never replay completed jobs. In-flight requests
        # may finish after another worker pauses their scope.
        return results


async def main(path: Path | None = None, *, funded: bool = False) -> None:
    sends = 0

    def respond(_request: httpx2.Request) -> httpx2.Response:
        nonlocal sends
        sends += 1
        if path and not funded:
            return httpx2.Response(
                429, json={"error": {"code": "credit_balance_exhausted"}}, headers={"x-should-retry": "false"}
            )
        if not path and sends == 1:
            return httpx2.Response(
                429,
                json={"error": {"code": "rate_limit_exceeded", "message": "synthetic throttle"}},
                headers={"retry-after-ms": "1"},
            )
        return httpx2.Response(
            200,
            json={
                "object": "list",
                "data": [{"object": "embedding", "index": 0, "embedding": [0.5]}],
                "model": "synthetic-embedding-model",
                "usage": {"prompt_tokens": 2, "total_tokens": 2},
            },
        )

    async with AsyncOpenAI(
        api_key="synthetic-key",
        base_url="https://api.openai.com/v1" if path else "https://queue.test/v1",
        http_client=httpx2.AsyncClient(
            transport=httpx2.MockTransport(respond), trust_env=False, follow_redirects=False
        ),
    ) as client:
        billing = SharedBilling(path) if path else None
        runner = QueueRunner("synthetic-embedding-model", token_limit=3, billing=billing)
        profile = Profile(client, "demo-org", "demo-project", "demo-key", payer="demo-payer")
        jobs = [
            Job(str(i), batch, profile, "demo/embeddings")
            for i, batch in enumerate(batches([[1, 2], [3, 4]], runner.token_limit))
        ]
        if billing:
            runner.deadline = 30
            results = await runner.run(jobs, workers=1)
            paused = sum(r.state == "paused" for r in results.values())
            print(f"Paused {paused} jobs after {sends} {'send' if sends == 1 else 'sends'}")
            if not funded:
                return
            pause = results["0"].billing
            assert pause is not None
            results.update(await runner.run([jobs[0]], probe=pause))
            if results["0"].state == "completed" and results["1"].state == "paused":
                results.update(await runner.run([jobs[1]]))
        else:
            results = await runner.run(jobs)
        print(f"Completed {sum(r.state == 'completed' for r in results.values())} jobs in {sends} sends")


def _first_worker(path: Path) -> None:
    asyncio.run(main(path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shared-billing", action="store_true", help="Share a mock billing pause across two processes")
    if parser.parse_args().shared_billing:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "queue.db"
            with concurrent.futures.ProcessPoolExecutor(max_workers=1) as worker:
                worker.submit(_first_worker, path).result()
            asyncio.run(main(path, funded=True))
    else:
        asyncio.run(main())
