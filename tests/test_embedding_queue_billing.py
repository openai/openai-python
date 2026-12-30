from __future__ import annotations

import json
import time
import asyncio
import sqlite3
import threading
import multiprocessing
from pathlib import Path
from contextlib import closing, contextmanager, asynccontextmanager
from dataclasses import replace
from unittest.mock import patch
from collections.abc import Callable, Coroutine, Generator, AsyncGenerator
from multiprocessing.connection import Connection

import httpx2
import pytest

from openai import AsyncOpenAI, RateLimitError, CallFinishedEvent, InternalServerError
from examples.embedding_queue import Job, Scope, Budget, Result, Profile, QueueRunner, BillingState, SharedBilling
from tests.test_embedding_queue import response, run_with_jitter


@asynccontextmanager
async def client(
    handler: Callable[[httpx2.Request], httpx2.Response]
    | Callable[[httpx2.Request], Coroutine[None, None, httpx2.Response]],
) -> AsyncGenerator[AsyncOpenAI, None]:
    with patch("socket.socket.connect", side_effect=AssertionError("Network disabled")):
        async with AsyncOpenAI(
            api_key="synthetic-key",
            base_url="https://api.openai.com/v1",
            http_client=httpx2.AsyncClient(
                transport=httpx2.MockTransport(handler), trust_env=False, follow_redirects=False
            ),
        ) as sdk:
            yield sdk


def job(
    sdk: AsyncOpenAI, number: int, *, org: str = "a", project: str = "b", key: str = "c", payer: str | None = "b"
) -> Job:
    routed = sdk.with_options(organization=org, project=project, api_key=f"synthetic-{org}-{project}-{key}")
    return Job(str(number), [[number]], Profile(routed, org, project, key, payer=payer), "one-pool")


def denial(kind: str = "key") -> httpx2.Response:
    code = {
        "key": "api_key_spend_limit_exceeded",
        "project": "project_spend_limit_exceeded",
        "organization": "organization_spend_limit_exceeded",
        "payer": "credit_balance_exhausted",
    }[kind]
    return response(429, code, **{"x-should-retry": "false"})


def receive(pipe: Connection) -> object:
    assert pipe.poll(30), "worker did not reply"
    return pipe.recv()


def worker(path: Path, pipe: Connection, probe: BillingState | None, race: bool) -> None:
    def reply(_req: httpx2.Request) -> httpx2.Response:
        if race:
            return response()
        pipe.send("dispatched")
        decision = receive(pipe)
        if decision == "lost":
            raise httpx2.ReadError("lost reply")
        return response() if decision == "funded" else denial(str(decision))

    async def send() -> None:
        async with client(reply) as sdk:
            runner = QueueRunner("synthetic", billing=SharedBilling(path), deadline=30)
            if race:
                pipe.send("ready")
                assert receive(pipe) == "start"
            result = (await runner.run([job(sdk, 100)], probe=probe))["100"]
            vector = result.output.data[0].embedding if result.output else None
            pipe.send((result.state, result.attempts, vector))

    asyncio.run(send())


@contextmanager
def peer(path: Path, probe: BillingState | None = None, *, race: bool = False) -> Generator[Connection, None, None]:
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    process = ctx.Process(target=worker, args=(path, child, probe, race))
    process.start()
    child.close()
    try:
        assert receive(parent) == ("ready" if race else "dispatched")
        yield parent
        process.join(30)
        assert process.exitcode == 0
    finally:
        parent.close()
        if process.is_alive():
            process.terminate()
            process.join(5)


@pytest.mark.parametrize(
    "code,scope",
    [
        ("credit_balance_exhausted", Scope("payer", "b", "a")),
        ("billing_not_active", Scope("payer", "b", "a")),
        ("project_spend_limit_exceeded", Scope("project", "b")),
        ("api_key_spend_limit_exceeded", Scope("key", "c")),
        ("organization_spend_limit_exceeded", Scope("organization", "a")),
    ],
)
@pytest.mark.parametrize("probe", [True, False])
async def test_confirmed_billing_issue_without_a_stop_header(
    tmp_path: Path, code: str, scope: Scope, probe: bool
) -> None:
    calls = []
    funded = False

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        return response(429, code) if number in (1, 2) and not funded else response()

    billing = SharedBilling(tmp_path / "billing.db")
    first = QueueRunner("synthetic", billing=billing, max_attempts=1)
    second = QueueRunner("synthetic", billing=SharedBilling(billing.path))
    async with client(reply) as sdk:
        payer = "b" if scope.kind == "payer" else None
        denied = job(sdk, 1, payer=payer)
        sibling = job(
            sdk,
            2,
            payer=payer,
            project="another" if scope.kind in ("payer", "organization") else "b",
            key="c" if scope.kind == "key" else "another",
        )
        if scope.kind == "payer":
            other = job(sdk, 3, key="other", payer="other")
        elif scope.kind == "key":
            other = job(sdk, 3, project="other", payer=None)
        else:
            other = job(sdk, 3, org="other", payer=None)
        failed = (await first.run([denied]))["1"]
        assert failed.state == "failed" and failed.billing is None
        wrong = next(s for s in billing.snapshot(other.profile).values() if s.scope.kind == scope.kind)
        assert billing.confirm_billing_issue(failed, before=wrong, code=code) is None
        before = billing.snapshot(denied.profile)[scope]
        assert before.code is None
        pause = billing.confirm_billing_issue(failed, before=before, code=code)
        assert pause and pause.scope == scope and pause.code == code
        results = await second.run([sibling, other], workers=1)
        assert results["2"].billing == pause and results["2"].attempts == 0
        assert results["3"].output and results["3"].output.data[0].embedding == [0.5]
        assert calls == [1, 3]
        funded = True
        if not probe:
            assert billing.confirm_change(pause)
        resumed = (await second.run([sibling], probe=pause if probe else None))["2"]
        assert resumed.output and resumed.output.data[0].embedding == [0.5]
        current = billing.snapshot(denied.profile)[scope]
        assert billing.confirm_billing_issue(failed, before=current, code=code) is None
        saved = (await first.run([denied]))["1"]
        assert saved.output and saved.output.data[0].embedding == [0.5]
        assert calls == [1, 3, 2, 1]


@pytest.mark.parametrize("stop", [False, True])
async def test_verified_organization_name_preserves_denials_and_probe_vectors(
    tmp_path: Path, stop: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = []
    code = "credit_balance_exhausted"

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        res = response(429, code) if len(calls) == 1 else response()
        if stop and res.status_code == 429:
            res.headers["x-should-retry"] = "false"
        res.headers["openai-organization"] = "example-team"
        res.headers["openai-project"] = req.headers["openai-project"]
        return res

    billing = SharedBilling(tmp_path / "billing.db")
    first = QueueRunner("synthetic", billing=billing, max_attempts=1)
    peer = QueueRunner("synthetic", billing=SharedBilling(billing.path))
    async with client(reply) as sdk:
        denied, sibling, funded = [
            replace(item, profile=replace(item.profile, organization_name="example-team"))
            for item in (job(sdk, 1), job(sdk, 2, project="another"), job(sdk, 3, payer="other"))
        ]
        result = (await first.run([denied]))["1"]
        pause = result.billing
        scope = Scope("payer", "b", "a")
        if not stop:
            before = billing.snapshot(denied.profile)[scope]
            pause = billing.confirm_billing_issue(result, before=before, code=code)
        assert pause and pause.scope == scope
        peers = await peer.run([sibling, funded], workers=1)
        assert peers["2"].billing == pause and peers["2"].attempts == 0
        assert peers["3"].output and peers["3"].output.data[0].embedding == [0.5]
        probed = (await first.run([denied], probe=pause))["1"]
        assert probed.output and probed.output.data[0].embedding == [0.5]
        resumed = (await peer.run([sibling]))["2"]
        assert resumed.output and resumed.output.data[0].embedding == [0.5]
        assert calls == [1, 3, 1, 2]
        assert "example-team" not in repr(denied.profile) + capsys.readouterr().out


@pytest.mark.parametrize(
    "name,projects,payer",
    [
        (None, ["b"], "b"),
        ("former-name", ["b"], "b"),
        ("example-team", ["other"], "b"),
        ("example-team", [], "b"),
        ("example-team", ["b", "other"], "b"),
        ("example-team", ["b"], None),
    ],
)
async def test_organization_name_cannot_choose_a_scope(
    tmp_path: Path, name: str | None, projects: list[str], payer: str | None
) -> None:
    rejected = denial("payer")
    rejected.headers["openai-organization"] = "example-team"
    rejected.headers.update([("openai-project", project) for project in projects])
    replies = iter([rejected, response()])
    async with client(lambda _: next(replies)) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(tmp_path / "billing.db"))
        a = job(sdk, 1, payer=payer)
        a = replace(a, profile=replace(a.profile, organization="example-team", organization_name=name))
        b = replace(a, name="2")
        results = await runner.run([a, b], workers=1)
        assert results["1"].state == "failed" and results["1"].billing is None
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]


async def test_organization_name_cannot_validate_default_headers() -> None:
    rejected = denial("payer")
    rejected.headers.update({"openai-organization": "example-team", "openai-project": "b"})
    replies = iter([rejected, response()])
    async with client(lambda _: next(replies)) as sdk:
        routed = sdk.with_options(default_headers={"OpenAI-Organization": "a", "OpenAI-Project": "b"})
        profile = Profile(routed, "a", "b", "c", payer="source", organization_name="example-team")
        jobs = [Job(str(i), [[i]], profile, "pool") for i in (1, 2)]
        results = await QueueRunner("synthetic").run(jobs, workers=1)
        assert results["1"].state == "failed"
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]


async def test_funding_denial_survives_a_retry_that_cannot_fit(tmp_path: Path) -> None:
    code = "credit_balance_exhausted"
    billing = SharedBilling(tmp_path / "billing.db")
    replies = iter([response(429, code), response()])
    async with client(lambda _: next(replies)) as sdk:
        runner = QueueRunner("synthetic", billing=billing, request_limit=1, window=60, deadline=5)
        failed = (await runner.run([job(sdk, 1)]))["1"]
        assert failed.state == "failed" and failed.attempts == 1
        assert isinstance(failed.error, RateLimitError) and failed.error.code == code
        before = billing.snapshot(job(sdk, 1).profile)[Scope("payer", "b", "a")]
        pause = billing.confirm_billing_issue(failed, before=before, code=code)
        assert pause
        peer = QueueRunner("synthetic", billing=SharedBilling(billing.path))
        results = await peer.run([job(sdk, 2), job(sdk, 3, payer="other", key="other")])
        assert results["2"].billing == pause and results["2"].attempts == 0
        assert results["3"].output and results["3"].output.data[0].embedding == [0.5]


async def test_funding_confirmation_cannot_use_an_earlier_rejection(tmp_path: Path) -> None:
    code = "credit_balance_exhausted"
    billing = SharedBilling(tmp_path / "billing.db")
    replies = iter([response(429, code), response(429, "rate_limit_exceeded")])
    async with client(lambda _: next(replies)) as sdk:
        runner = QueueRunner("synthetic", billing=billing, request_limit=2, window=60, deadline=5)
        failed = (await runner.run([job(sdk, 1)]))["1"]
        assert failed.state == "failed" and failed.attempts == 2
        assert isinstance(failed.error, RateLimitError) and failed.error.code == "rate_limit_exceeded"
        before = billing.snapshot(job(sdk, 1).profile)[Scope("payer", "b", "a")]
        assert billing.confirm_billing_issue(failed, before=before, code=code) is None


async def test_funding_confirmation_cannot_switch_scope_or_undo_a_change(tmp_path: Path) -> None:
    code = "credit_balance_exhausted"
    scope = Scope("payer", "b", "a")
    billing = SharedBilling(tmp_path / "billing.db")
    replies = iter([response(429, code), response()])
    async with client(lambda _: next(replies)) as sdk:
        runner = QueueRunner("synthetic", billing=billing, max_attempts=1)
        denied = job(sdk, 1)
        failed = (await runner.run([denied]))["1"]
        before = billing.snapshot(denied.profile)[scope]
        wrong = billing.snapshot(job(sdk, 2, org="other").profile)[Scope("payer", "b", "other")]
        assert billing.confirm_billing_issue(failed, before=wrong, code=code) is None
        assert billing.confirm_billing_issue(failed, before=before, code="billing_not_active") is None
        other = SharedBilling(tmp_path / "other.db")
        assert other.confirm_billing_issue(failed, before=before, code=code) is None
        peer_billing = SharedBilling(billing.path)
        assert peer_billing.confirm_change(peer_billing.snapshot(denied.profile)[scope])
        assert billing.confirm_billing_issue(failed, before=before, code=code) is None
        peer_result = (await runner.run([job(sdk, 2)]))["2"]
        assert peer_result.output and peer_result.output.data[0].embedding == [0.5]


@pytest.mark.parametrize(
    "code,payer,headers",
    [
        ("credit_balance_exhausted", None, {}),
        ("credit_balance_exhausted", "b", {"openai-project": "other"}),
        ("billing_not_active", "b", {"openai-organization": "other"}),
        ("credit_balance_exhausted", "b", {"x-should-retry": "true"}),
        ("billing_not_active", "b", {"retry-after": "0"}),
        ("insufficient_quota", "b", {}),
        ("organization_usage_limit_exceeded", "b", {}),
        ("rate_limit_exceeded", "b", {}),
    ],
)
async def test_ineligible_denial_cannot_be_confirmed_as_a_billing_issue(
    tmp_path: Path, code: str, payer: str | None, headers: dict[str, str]
) -> None:
    replies = iter([response(429, code, **headers), response()])
    billing = SharedBilling(tmp_path / "billing.db")
    async with client(lambda _: next(replies)) as sdk:
        runner = QueueRunner("synthetic", billing=billing, max_attempts=1)
        failed = (await runner.run([job(sdk, 1, payer=payer)]))["1"]
        assert failed.state == "failed"
        scope = Scope("organization", "a") if code == "organization_usage_limit_exceeded" else Scope("payer", "b", "a")
        before = billing.snapshot(job(sdk, 2).profile)[scope]
        assert billing.confirm_billing_issue(failed, before=before, code=code) is None
        received = (await runner.run([job(sdk, 2)]))["2"]
        assert received.output and received.output.data[0].embedding == [0.5]


@pytest.mark.parametrize("already_paused", [True, False])
@pytest.mark.parametrize("scope", [Scope("key", "c"), Scope("payer", "b", "a")])
async def test_old_reply_after_funding_cannot_pause_new_work(
    tmp_path: Path, already_paused: bool, scope: Scope
) -> None:
    path = tmp_path / "billing.db"
    billing = SharedBilling(path)
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        return denial(scope.kind) if number in (1, 3) else response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=billing)
        with peer(path) as old:
            before = billing.snapshot(job(sdk, 1).profile)[scope]
            if already_paused:
                current = (await runner.run([job(sdk, 1)]))["1"].billing
                assert current and not billing.confirm_change(before)
                before = current
            assert billing.confirm_change(before)
            old.send(scope.kind)
            assert receive(old) == ("failed", 1, None)
        results = await runner.run([job(sdk, i) for i in range(2, 5)], workers=1)
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]
        assert results["3"].state == results["4"].state == "paused"
        assert calls == ([1, 2, 3] if already_paused else [2, 3])
        assert not billing.confirm_change(before)


@pytest.mark.parametrize("renewed", [False, True])
async def test_overlapping_credit_denials_resume_only_the_matching_pause(tmp_path: Path, renewed: bool) -> None:
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        if number == 2:
            return response(504)
        if number in (1, 3) and calls.count(number) == 1:
            return denial("payer")
        return response()

    async with client(reply) as sdk:
        billing = SharedBilling(tmp_path / "billing.db")
        runner = QueueRunner("synthetic", billing=billing, deadline=30)
        sibling = job(sdk, 1, project="another")
        with peer(billing.path) as old:
            pause = (await runner.run([sibling]))["1"].billing
            assert pause
            if renewed:
                assert billing.confirm_change(pause)
                pause = (await runner.run([job(sdk, 3)]))["3"].billing
                assert pause
            uncertain = (await runner.run([job(sdk, 2)], probe=pause))["2"]
            assert uncertain.state == "unknown"
            old.send("payer")
            assert receive(old) == ("failed" if renewed else "paused", 1, None)
        checked = (await runner.run([job(sdk, 4)]))["4"]
        assert checked.billing and (await runner.run([job(sdk, 4)], probe=checked.billing))["4"].attempts == 0
        assert billing.confirm_change(pause)
        resumed = [sibling, job(sdk, 3 if renewed else 100)]
        results = await runner.run([job(sdk, 2), *resumed], workers=1)
        assert results["2"].attempts == 0
        for item in resumed:
            output = results[item.name].output
            assert output and output.data[0].embedding == [0.5]
        assert calls == ([1, 3, 2, 1, 3] if renewed else [1, 2, 1, 100])


@pytest.mark.parametrize("outcome", ["funded", "lost", "newer denial", "overlap"])
async def test_only_one_probe_and_no_stale_release(tmp_path: Path, outcome: str) -> None:
    path = tmp_path / "billing.db"
    billing = SharedBilling(path)
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        if number == 4 and outcome == "overlap":
            return denial("organization")
        return denial() if number in (1, 4) else response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=billing)
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause
        with peer(path, pause) as winner:
            second = (await runner.run([job(sdk, 2)], probe=pause))["2"]
            assert (second.state, second.attempts) == ("paused", 0)
            funded = (await runner.run([job(sdk, 3, key="other")]))["3"]
            assert funded.output and funded.output.data[0].embedding == [0.5]
            if outcome == "newer denial":
                assert billing.confirm_change(pause)
                assert (await runner.run([job(sdk, 4)]))["4"].state == "paused"
            if outcome == "overlap":
                assert (await runner.run([job(sdk, 4, key="other")]))["4"].state == "paused"
            winner.send("lost" if outcome == "lost" else "funded")
            assert receive(winner) == (("unknown", 1, None) if outcome == "lost" else ("completed", 1, [0.5]))
        restarted = QueueRunner("synthetic", billing=SharedBilling(path))
        assert (await restarted.run([job(sdk, 5)], probe=pause))["5"].attempts == 0
        fresh = (await restarted.run([job(sdk, 6)]))["6"]
        if outcome == "funded":
            assert fresh.state == "completed" and calls == [1, 3, 6]
        else:
            assert fresh.state == "paused" and fresh.billing
            assert fresh.billing.scope.kind == ("organization" if outcome == "overlap" else "key")
            assert calls == ([1, 3] if outcome == "lost" else [1, 3, 4])
            assert billing.confirm_change(fresh.billing)
        assert (await restarted.run([job(sdk, 100)]))["100"].attempts == 0


async def test_two_processes_start_probes_together(tmp_path: Path) -> None:
    path = tmp_path / "billing.db"
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        return denial() if len(calls) == 1 else response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(path))
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause
        with peer(path, pause, race=True) as other:
            other.send("start")
            local = (await runner.run([job(sdk, 2)], probe=pause))["2"]
            remote = receive(other)
            if local.output:
                assert local.output.data[0].embedding == [0.5] and calls == [1, 2]
                assert remote in (("failed", 0, None), ("paused", 0, None))
            else:
                assert local.attempts == 0 and calls == [1]
                assert remote == ("completed", 1, [0.5])
        assert (await runner.run([job(sdk, 3)]))["3"].state == "completed"


async def test_restart_after_funding_keeps_completed_and_uncertain_jobs(tmp_path: Path) -> None:
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        if number == 2:
            raise httpx2.ReadError("lost reply")
        if number == 3 and len(calls) == 3:
            return denial()
        return response()

    path = tmp_path / "billing.db"
    async with client(reply) as sdk:
        jobs = [job(sdk, i, payer=None) for i in range(1, 5)]
        first = await QueueRunner("synthetic", billing=SharedBilling(path)).run(jobs, workers=1)
        assert [r.state for r in first.values()] == ["completed", "unknown", "paused", "paused"]
        pause = first["3"].billing
        assert pause is not None
        billing = SharedBilling(path)
        assert billing.confirm_change(pause)
        again = await QueueRunner("synthetic", billing=billing).run([job(sdk, i) for i in range(1, 5)], workers=1)
        assert calls == [1, 2, 3, 3, 4]
        assert again["1"].attempts == again["2"].attempts == 0
        assert again["3"].state == again["4"].state == "completed"
        output = first["1"].output
        assert output and output.data[0].embedding == [0.5]
        assert first["2"].state == "unknown" and first["2"].error is not None


async def test_denial_survives_a_busy_writer(tmp_path: Path) -> None:
    path = tmp_path / "billing.db"
    locked = threading.Event()

    def write() -> None:
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            locked.set()
            time.sleep(0.7)

    writer = threading.Thread(target=write)

    def reply(_req: httpx2.Request) -> httpx2.Response:
        if not locked.is_set():
            writer.start()
            assert locked.wait(5)
            return denial()
        return response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(path), deadline=0.5)
        try:
            # Only the denied job needs a deadline shorter than the database lock.
            denied = (await runner.run([job(sdk, 1)]))["1"]
            assert denied.state == "paused" and denied.billing
            fresh = QueueRunner("synthetic", billing=SharedBilling(path))
            results = await fresh.run([job(sdk, 2, key="other"), job(sdk, 3)], workers=1)
            assert results["2"].output and results["2"].output.data[0].embedding == [0.5]
            assert (results["3"].state, results["3"].attempts, results["3"].billing) == ("paused", 0, denied.billing)
        finally:
            writer.join(5)


@pytest.mark.parametrize("status", [408, 500, 502, 503, 504])
async def test_ambiguous_gateway_reply_stays_claimed_after_restart(tmp_path: Path, status: int) -> None:
    path = tmp_path / "billing.db"
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        return response(status) if len(calls) == 1 else response()

    async with client(reply) as sdk:
        first = (await QueueRunner("synthetic", billing=SharedBilling(path)).run([job(sdk, 1)]))["1"]
        restarted = QueueRunner("synthetic", billing=SharedBilling(path))
        results = await restarted.run([job(sdk, 1), job(sdk, 2)], workers=1)
        assert calls == [1, 2]
        assert results["1"].attempts == 0 and results["2"].state == "completed"
        assert first.state == "unknown" and first.error is not None


@pytest.mark.parametrize("stop", [False, True])
@pytest.mark.parametrize(
    "code,conflict",
    [
        ("credit_balance_exhausted", "data"),
        ("credit_balance_exhausted", "usage"),
        ("credit_balance_exhausted", "type"),
        ("organization_usage_limit_exceeded", "data"),
        ("organization_usage_limit_exceeded", "usage"),
    ],
)
async def test_ambiguous_billing_reply_stays_claimed_without_pausing_peers(
    tmp_path: Path, stop: bool, code: str, conflict: str
) -> None:
    kind = "tokens" if conflict == "type" else "insufficient_quota"
    body = {"error": {"code": code, "type": kind}}
    if conflict != "type":
        body[conflict] = response().json()[conflict]
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        if len(calls) == 1:
            return httpx2.Response(429, headers={"x-should-retry": "false"} if stop else {}, json=body)
        return response()

    billing = SharedBilling(tmp_path / "billing.db")
    async with client(reply) as sdk:
        first = job(sdk, 1)
        runner = QueueRunner("synthetic", billing=billing)
        result = (await runner.run([first]))["1"]
        assert result.state == "unknown" and result.attempts == 1
        assert isinstance(result.error, RateLimitError) and result.error.response.json() == body
        scope = Scope("organization", "a") if code == "organization_usage_limit_exceeded" else Scope("payer", "b", "a")
        before = billing.snapshot(first.profile)[scope]
        assert billing.confirm_billing_issue(result, before=before, code=code) is None
        worker = QueueRunner("synthetic", billing=SharedBilling(billing.path))
        results = await worker.run([first, job(sdk, 2)], workers=1)
        assert results["1"].attempts == 0
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]
        assert calls == [1, 2]


async def test_rotating_key_denial_does_not_pause_the_next_key() -> None:
    keys = iter(["synthetic-capped", "synthetic-funded"])
    calls = []

    async def supply_key() -> str:
        return next(keys)

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        return denial("key") if req.headers["authorization"] == "Bearer synthetic-capped" else response()

    async with client(reply) as sdk:
        routed = sdk.with_options(api_key=supply_key, organization="a", project="b")
        profile = Profile(routed, "a", "b", "c")
        jobs = [Job(str(n), [[n]], profile, "pool") for n in (1, 2)]
        results = await QueueRunner("synthetic").run(jobs, workers=1)
        assert results["1"].state == "failed" and isinstance(results["1"].error, RateLimitError)
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]
        assert calls == [1, 2]


@pytest.mark.parametrize("late", [False, True])
async def test_deadline_or_observer_cannot_hide_failed_pause_write(tmp_path: Path, late: bool) -> None:
    async def reply(_req: httpx2.Request) -> httpx2.Response:
        if late:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return denial()
        return denial()

    async def observe(_event: CallFinishedEvent) -> None:
        await asyncio.Event().wait()

    async with client(reply) as sdk:
        sdk = sdk.with_options(on_call_finished=observe)
        billing = SharedBilling(tmp_path / "billing.db")
        runner = QueueRunner("synthetic", billing=billing, deadline=0.5)
        progress: dict[str, Result] = {}
        with patch.object(billing, "_change", side_effect=sqlite3.OperationalError), pytest.raises(sqlite3.Error):
            await runner.run([job(sdk, 1), job(sdk, 2)], workers=1, progress=progress)
        assert isinstance(progress["1"].error, RateLimitError) and progress["2"].state == "unsent"
        assert (await runner.run([job(sdk, 1)]))["1"].attempts == 0


async def test_configured_query_preserves_probe_vectors(tmp_path: Path) -> None:
    replies = iter([denial(), response(), response()])
    async with client(lambda _: next(replies)) as sdk:
        sdk = sdk.with_options(default_query={"demo": "1"})
        runner = QueueRunner("synthetic", billing=SharedBilling(tmp_path / "billing.db"))
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause
        probe = (await runner.run([job(sdk, 2)], probe=pause))["2"]
        assert probe.output and probe.output.data[0].embedding == [0.5]
        assert (await runner.run([job(sdk, 3)]))["3"].state == "completed"


@pytest.mark.parametrize("shared", [False, True])
async def test_unknown_payer_does_not_stop_other_projects(
    tmp_path: Path, shared: bool, capsys: pytest.CaptureFixture[str]
) -> None:
    replies = iter([response(429, "billing_not_active", **{"x-should-retry": "false"}), response()])
    async with client(lambda _: next(replies)) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(tmp_path / "billing.db") if shared else None)
        results = await runner.run([job(sdk, 1, payer=None), job(sdk, 2, project="other")], workers=1)
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]
        assert results["1"].state == "failed" and results["1"].error
        notice = capsys.readouterr().out
        assert "Paused" not in notice and "Confirm which organization pays" in notice
        assert "review payment details" in notice
        assert "https://help.openai.com/en/articles/6614161-how-can-i-contact-support" in notice
        assert "platform.openai.com" not in notice


@pytest.mark.parametrize("code", ["billing_not_active", "credit_balance_exhausted"])
async def test_funding_pause_follows_only_verified_payer_within_api_org(
    tmp_path: Path, code: str, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        if number == 1:
            return response(429, code, **{"x-should-retry": "false"})
        return denial("organization") if number == 6 else response()

    path = tmp_path / "billing.db"
    async with client(reply) as sdk:
        first = QueueRunner("synthetic", billing=SharedBilling(path))
        payer = (await first.run([job(sdk, 1)]))["1"].billing
        assert payer and payer.scope.kind == "payer" and payer.path == ("a", "b")
        notice = capsys.readouterr().out
        assert "Confirm which organization pays" in notice and "platform.openai.com" not in notice
        billing = SharedBilling(path)
        peer_runner = QueueRunner("synthetic", billing=billing)
        sibling = job(sdk, 2, project="another")
        # The payer alias also names a project. It must not pause that project's other keys.
        unaffected = [
            job(sdk, 3, key="other", payer="other"),
            job(sdk, 4, key="unknown", payer=None),
            job(sdk, 5, org="other"),
        ]
        results = await peer_runner.run([sibling, *unaffected], workers=1)
        assert results["2"].billing == payer and results["2"].attempts == 0
        for item in unaffected:
            output = results[item.name].output
            assert output and output.data[0].embedding == [0.5]
        cap = (await peer_runner.run([job(sdk, 6, payer=None)]))["6"].billing
        assert cap and (await first.run([sibling], probe=payer))["2"].billing == cap
        assert billing.confirm_change(cap)
        assert (await first.run([sibling], probe=payer))["2"].state == "completed"
        assert calls == [1, 3, 4, 5, 6, 2]


async def test_speculative_pickup_preserves_time_for_the_second_refill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    async def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        await asyncio.sleep(0.075 if number == 2 else 0.001)
        return response()

    async with client(reply) as sdk:
        runner = QueueRunner(
            "synthetic",
            request_limit=2,
            token_limit=4,
            window=0.100,
            deadline=0.175,
            billing=SharedBilling(tmp_path / "billing.db"),
        )
        runner.budgets["one-pool"] = Budget(requests=1, tokens=1, reset_at=0.100)
        jobs = [
            replace(job(sdk, 1, key="other"), inputs=[[1] * 4]),
            replace(job(sdk, 2), inputs=[[2] * 3]),
            job(sdk, 3),
        ]
        results = await run_with_jitter(monkeypatch, runner.run(jobs, workers=2), jitter=(0.0,))
        assert calls == [2, 1, 3]
        assert all(r.output and r.output.data[0].embedding == [0.5] for r in results.values())


@pytest.mark.parametrize("workers,slow", [(1, False), (2, False), (2, True)])
async def test_resumed_job_keeps_its_place_and_original_timer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, workers: int, slow: bool
) -> None:
    calls = []

    async def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        if len(calls) == 1:
            return denial()
        if number == 1 and slow:
            await asyncio.sleep(0.200)
        return response()

    async with client(reply) as sdk:
        billing = SharedBilling(tmp_path / "billing.db")
        first = job(sdk, 1)

        async def run() -> dict[str, Result]:
            runner = QueueRunner("synthetic", billing=billing, deadline=0.150)
            pause = (await runner.run([first]))["1"].billing
            assert pause and billing.confirm_change(pause)
            fresh = QueueRunner("synthetic", billing=billing, request_limit=1, window=0.200)
            results = await fresh.run([first, job(sdk, 2, key="other")], workers=workers)
            assert (await fresh.run([first]))["1"].attempts == 0
            return results

        results = await run_with_jitter(monkeypatch, run(), jitter=(0.0,))
        assert calls == [1, 1, 2]
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]
        if slow:
            assert results["1"].state == "unknown" and isinstance(results["1"].error, asyncio.TimeoutError)
        else:
            assert results["1"].output and results["1"].output.data[0].embedding == [0.5]


@pytest.mark.parametrize("status", [429, 503])
async def test_transient_probe_paces_only_its_rate_pool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    calls = []
    loop = asyncio.get_running_loop()

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append((number, loop.time()))
        if number == 1:
            return denial()
        if number == 2 or (number == 3 and loop.time() < calls[1][1] + 1):
            code = "server_is_overloaded" if status == 503 else "rate_limit_exceeded"
            return response(status, code, **{"retry-after": "1"})
        return response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(tmp_path / "billing.db"))

        async def run() -> dict[str, Result]:
            pause = (await runner.run([job(sdk, 1)]))["1"].billing
            assert pause
            probe = (await runner.run([job(sdk, 2)], probe=pause))["2"]
            assert probe.attempts == 1
            if status == 503:
                assert probe.state == "unknown" and isinstance(probe.error, InternalServerError)
            else:
                assert probe.state == "failed" and isinstance(probe.error, RateLimitError)
            spent = (await runner.run([job(sdk, 5)]))["5"].billing
            assert spent and (await runner.run([job(sdk, 5)], probe=spent))["5"].attempts == 0
            results = await runner.run(
                [job(sdk, 3, key="other"), replace(job(sdk, 4, key="third"), rate_scope="other")]
            )
            if status == 503:
                assert runner.billing and runner.billing.confirm_change(spent)
                assert (await runner.run([job(sdk, 2)]))["2"].attempts == 0
            return results

        results = await run_with_jitter(monkeypatch, run(), jitter=(0.0,))
        assert [n for n, _ in calls] == [1, 2, 4, 3]
        assert calls[2][1] < calls[1][1] + 1 <= calls[3][1]
        assert all(r.output and r.output.data[0].embedding == [0.5] for r in results.values())


@pytest.mark.parametrize(
    "shared,status,requests,tokens",
    [(False, 429, 1, 10), (False, 503, 1, 10), (True, 429, 1, 10), (True, 429, 10, 1), (True, 503, 1, 10)],
)
async def test_peers_get_a_full_window_after_cooldown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, shared: bool, status: int, requests: int, tokens: int
) -> None:
    loop = asyncio.get_running_loop()
    sent: dict[int, float] = {}

    def reply(req: httpx2.Request) -> httpx2.Response:
        n = json.loads(req.content)["input"][0][0]
        sent[n] = loop.time()
        if n == 0:
            return denial()
        if n == 1:
            return response(status, "server_error" if status == 503 else "rate_limit_exceeded", **{"retry-after": "2"})
        if n == 3 and sent[3] < sent[2] + 1:
            return response(429, **{"retry-after": "2"})
        return response()

    async with client(reply) as sdk:
        billing = SharedBilling(tmp_path / "billing.db") if shared else None
        runner = QueueRunner("synthetic", billing=billing, request_limit=requests, token_limit=tokens)

        async def run() -> dict[str, Result]:
            pause = None
            if shared:
                pause = (await runner.run([replace(job(sdk, 0), rate_scope="setup")]))["0"].billing
                assert pause
            else:
                runner.max_attempts = 1
            limited = (await runner.run([job(sdk, 1)], probe=pause))["1"]
            assert limited.state == ("unknown" if shared and status == 503 else "failed")
            await asyncio.sleep(sent[1] + 1.200 - loop.time())
            peers = [job(sdk, i, key="other") for i in (2, 3)]
            return await runner.run([*peers, replace(job(sdk, 4, key="third"), rate_scope="healthy")])

        results = await run_with_jitter(monkeypatch, run(), jitter=(0.0,))
        assert all(r.attempts == 1 and r.output and r.output.data[0].embedding == [0.5] for r in results.values())
        assert sent[4] < sent[1] + 2 <= sent[2]
        assert sent[3] >= sent[2] + 1


@pytest.mark.parametrize("begin", ["BEGIN IMMEDIATE", "BEGIN EXCLUSIVE"])
async def test_funded_jobs_can_wait_for_another_sqlite_writer(tmp_path: Path, begin: str) -> None:
    path = tmp_path / "billing.db"
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        return denial() if len(calls) == 1 else response()

    async with client(reply) as sdk:
        billing = SharedBilling(path)
        runner = QueueRunner("synthetic", billing=billing)
        jobs = [job(sdk, 1), job(sdk, 2)]
        paused = await runner.run(jobs, workers=1)
        assert calls == [1] and paused["2"].billing == paused["1"].billing
        assert paused["1"].billing and billing.confirm_change(paused["1"].billing)
        with closing(sqlite3.connect(path, check_same_thread=False)) as writer:
            writer.execute(begin)
            if begin == "BEGIN EXCLUSIVE":
                # The deadline read must yield so the event loop can release the lock.
                release_read = asyncio.get_running_loop().call_later(0.400, writer.commit)
                cleanup = release_read.cancel
            else:
                release = threading.Timer(0.400, writer.commit)
                release.start()
                cleanup = release.join
            try:
                funded = await runner.run(jobs, workers=1)
            finally:
                cleanup()
        assert calls == [1, 1, 2]
        assert all(r.output and r.output.data[0].embedding == [0.5] for r in funded.values())


async def test_expired_resume_releases_worker_before_the_lock_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        return denial() if len(calls) <= 2 else response()

    async with client(reply) as sdk:
        billing = SharedBilling(tmp_path / "billing.db")
        jobs = [job(sdk, n, key=str(n)) for n in (1, 2, 3)]

        async def run() -> dict[str, Result]:
            for item, deadline in ((jobs[0], 0.150), (jobs[1], 0.380)):
                old = QueueRunner("synthetic", billing=billing, deadline=deadline)
                pause = (await old.run([item]))[item.name].billing
                assert pause and billing.confirm_change(pause)
            fresh = QueueRunner("synthetic", billing=billing, request_limit=1, window=0.200)
            async with fresh.lock:
                resumed = asyncio.create_task(fresh.run(jobs[:2], workers=1))
                await asyncio.sleep(0.200)
                # The expired job's worker should already be waiting for job 2's turn.
                other = asyncio.create_task(fresh.run(jobs[2:]))
                await asyncio.sleep(0.050)
            first, second = await asyncio.gather(resumed, other)
            return {**first, **second}

        results = await run_with_jitter(monkeypatch, run(), jitter=(0.0,))
        assert calls == [1, 2, 2, 3]
        assert results["1"].attempts == 0 and isinstance(results["1"].error, asyncio.TimeoutError)
        assert all(r.output and r.output.data[0].embedding == [0.5] for r in (results["2"], results["3"]))


def delay_deadline_write(monkeypatch: pytest.MonkeyPatch, billing: SharedBilling, name: str, delay: float) -> None:
    deadline = billing._deadline

    def delayed_deadline(job: Job, end: float, *, start: bool) -> float:
        if job.name == name and start:
            loop = asyncio.get_running_loop()
            clock = loop.time
            monkeypatch.setattr(loop, "time", lambda: clock() + delay)
            monkeypatch.setattr(billing, "_deadline", deadline)
        return deadline(job, end, start=start)

    monkeypatch.setattr(billing, "_deadline", delayed_deadline)


@pytest.mark.parametrize("delayed_write", ["deadline", "admission"])
@pytest.mark.parametrize("reset_at,blocked_until", [(0.0, 0.0), (0.100, 0.0), (0.300, 0.0), (0.100, 0.200)])
async def test_admission_delay_counts_toward_wait_but_not_a_new_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reset_at: float, blocked_until: float, delayed_write: str
) -> None:
    loop = asyncio.get_running_loop()
    calls = []
    billing = SharedBilling(tmp_path / "billing.db")
    read = billing._read

    def delayed_read(db: sqlite3.Connection, profile: Profile) -> dict[Scope, BillingState]:
        # Simulate a 150 ms lock wait during the first admission on the same clock as the refills.
        clock = loop.time
        monkeypatch.setattr(loop, "time", lambda: clock() + 0.150)
        monkeypatch.setattr(billing, "_read", read)
        return read(db, profile)

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append((json.loads(req.content)["input"][0][0], loop.time()))
        return response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=billing, request_limit=1, window=0.100, deadline=0.400)
        runner.budgets["one-pool"] = Budget(requests=1, reset_at=reset_at, blocked_until=blocked_until)
        if delayed_write == "deadline":
            delay_deadline_write(monkeypatch, billing, "1", 0.150)
        else:
            monkeypatch.setattr(billing, "_read", delayed_read)

        async def run() -> dict[str, Result]:
            first = job(sdk, 1)
            results = await runner.run([first, job(sdk, 2, key="other")], workers=1)
            assert (await runner.run([first]))["1"].attempts == 0
            return results

        results = await run_with_jitter(monkeypatch, run(), jitter=(0.0,))
        assert [n for n, _ in calls] == [1, 2]
        ready = max(0.150, reset_at, blocked_until)
        assert ready <= calls[0][1] < ready + 0.020
        assert calls[1][1] >= calls[0][1] + 0.100
        assert all(r.output and r.output.data[0].embedding == [0.5] for r in results.values())


@pytest.mark.parametrize("delay,order", [(0.020, [1, 3, 2]), (0.120, [1, 2, 3])])
async def test_refill_while_saving_deadline_preserves_older_job(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, delay: float, order: list[int]
) -> None:
    calls = []
    billing = SharedBilling(tmp_path / "billing.db")

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        return response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=billing, token_limit=2, window=0.100, deadline=0.190)
        jobs = [job(sdk, 1), replace(job(sdk, 2), inputs=[[2, 2]]), job(sdk, 3, key="other")]
        delay_deadline_write(monkeypatch, billing, "2", delay)
        results = await run_with_jitter(monkeypatch, runner.run(jobs, workers=2), jitter=(0.0,))
        assert calls == order
        assert all(r.attempts == 1 and r.output and r.output.data[0].embedding == [0.5] for r in results.values())


@pytest.mark.parametrize("delay", [0.020, 0.070])
async def test_funded_peer_can_send_after_cooldown_before_refill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, delay: float
) -> None:
    calls = []
    billing = SharedBilling(tmp_path / "billing.db")
    loop = asyncio.get_running_loop()

    def reply(req: httpx2.Request) -> httpx2.Response:
        n = json.loads(req.content)["input"][0][0]
        calls.append((n, loop.time()))
        if len(calls) == 1:
            return denial()
        if n == 1:
            return response(503, "server_error", **{"retry-after-ms": "50"})
        return response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=billing, token_limit=2, window=0.100, deadline=0.240)
        smaller = job(sdk, 3, key="other")
        delay_deadline_write(monkeypatch, billing, "2", delay)

        async def run() -> dict[str, Result]:
            pause = (await runner.run([smaller]))["3"].billing
            assert pause and billing.confirm_change(pause)
            await asyncio.sleep(0.100)
            return await runner.run([job(sdk, 1), replace(job(sdk, 2), inputs=[[2, 2]]), smaller], workers=1)

        results = await run_with_jitter(monkeypatch, run(), jitter=(0.0,))
        assert results["1"].state == "unknown" and results["1"].attempts == 1
        assert [n for n, _ in calls] == [3, 1, 3, 2]
        assert calls[1][1] + 0.050 <= calls[2][1] < calls[1][1] + 0.100 <= calls[3][1]
        for n in ("2", "3"):
            r = results[n]
            assert r.attempts == 1 and r.output and r.output.data[0].embedding == [0.5]


async def test_requeued_job_keeps_its_original_deadline(tmp_path: Path) -> None:
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        return denial() if len(calls) == 1 else response()

    path = tmp_path / "billing.db"
    async with client(reply) as sdk:
        billing = SharedBilling(path)
        runner = QueueRunner("synthetic", billing=billing)
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause is not None
        runner.deadline = 0.5
        assert (await runner.run([job(sdk, 100, payer=None)]))["100"].state == "paused"
        await asyncio.sleep(0.51)
        with peer(path, pause, race=True) as other:
            other.send("start")
            assert receive(other) == ("failed", 0, None)
        restarted = QueueRunner("synthetic", billing=SharedBilling(path))
        fresh = (await restarted.run([job(sdk, 3)], probe=pause))["3"]
        assert fresh.state == "completed"
        assert calls == [1, 3]


async def test_overlap_and_reused_names_do_not_cross_tenants(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        if number in (1, 2, 3):
            return denial(["key", "project", "organization"][number - 1])
        return response()

    path = tmp_path / "billing.db"
    async with client(reply) as sdk:
        billing = SharedBilling(path)
        one = QueueRunner("synthetic", billing=billing)
        two = QueueRunner("synthetic", billing=SharedBilling(path))
        key = (await one.run([job(sdk, 1)]))["1"].billing
        project = (await two.run([job(sdk, 2, key="private-key")]))["2"].billing
        org = (await one.run([job(sdk, 3, project="private-project")]))["3"].billing
        assert key and project and org
        assert [s.scope.kind for s in (key, project, org)] == ["key", "project", "organization"]
        assert key.path == ("a", "b", "c")
        notice = capsys.readouterr().out
        assert [line.split()[-1] for line in notice.splitlines()] == [
            "https://platform.openai.com/api-keys",
            "https://platform.openai.com/settings/",
            "https://developers.openai.com/api/docs/guides/spend-limits",
        ]
        assert "Confirm which API organization this request used" in notice
        assert "owner of that organization" in notice
        assert "private" not in notice and "synthetic failure" not in notice
        other = job(sdk, 4, org="other")
        assert (await two.run([other], probe=key))["4"].attempts == 0
        assert (await two.run([other]))["4"].state == "completed"
        assert (await two.run([job(sdk, 5)], probe=key))["5"].billing == org
        assert billing.confirm_change(org)
        assert (await two.run([job(sdk, 5)], probe=key))["5"].billing == project
        assert billing.confirm_change(project)
        assert (await two.run([job(sdk, 5)]))["5"].billing == key
        assert (await two.run([job(sdk, 5)], probe=key))["5"].state == "completed"
        assert calls == [1, 2, 3, 4, 5]


@pytest.mark.parametrize(
    "status,code,headers",
    [
        (429, "credit_balance_exhausted", {}),
        (429, "credit_balance_exhausted", {"x-should-retry": "true"}),
        (429, "insufficient_quota", {"x-should-retry": "false"}),
        (429, "rate_limit_exceeded", {"x-should-retry": "false"}),
        (403, "project_spend_limit_exceeded", {"x-should-retry": "false"}),
        (429, "project_spend_limit_exceeded", {"x-should-retry": "false", "openai-project": "wrong"}),
    ],
)
async def test_unconfirmed_or_mismatched_denial_cannot_pause(
    tmp_path: Path, status: int, code: str, headers: dict[str, str]
) -> None:
    replies = iter([response(status, code, **headers), response()])
    async with client(lambda _: next(replies)) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(tmp_path / "billing.db"), max_attempts=1)
        results = await runner.run([job(sdk, 1), job(sdk, 2)], workers=1)
        assert results["1"].state == "failed" and results["1"].error
        assert results["2"].state == "completed"


@pytest.mark.parametrize("header", ["openai-project", "openai-organization"])
@pytest.mark.parametrize("code", ["credit_balance_exhausted", "billing_not_active", "project_spend_limit_exceeded"])
async def test_local_billing_denial_for_another_scope_leaves_peers_running(
    header: str, code: str, capsys: pytest.CaptureFixture[str]
) -> None:
    replies = iter([response(429, code, **{"x-should-retry": "false", header: "other"}), response()])
    async with client(lambda _: next(replies)) as sdk:
        results = await QueueRunner("synthetic").run([job(sdk, 1), job(sdk, 2)], workers=1)
        assert results["1"].state == "failed" and results["1"].attempts == 1
        assert isinstance(results["1"].error, RateLimitError)
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]
        assert not capsys.readouterr().out


async def test_local_billing_pause_uses_client_ids_and_only_the_matching_funding_source() -> None:
    replies = iter(
        [
            response(
                429,
                "credit_balance_exhausted",
                **{"x-should-retry": "false", "openai-organization": "a", "openai-project": "b"},
            ),
            response(),
        ]
    )
    async with client(lambda _: next(replies)) as sdk:
        sdk = sdk.with_options(base_url="https://queue.test/v1")
        jobs = [
            replace(item, profile=replace(item.profile, organization="org-alias", project="project-alias"))
            for item in (job(sdk, 1), job(sdk, 2), job(sdk, 3, key="d", payer="other"))
        ]
        results = await QueueRunner("synthetic").run(jobs, workers=1)
        assert results["1"].scope == results["2"].scope == Scope("payer", "b", "org-alias")
        assert results["2"].state == "paused" and results["2"].attempts == 0
        assert results["3"].output and results["3"].output.data[0].embedding == [0.5]


@pytest.mark.parametrize(
    "sent,echo,project,payer,paused",
    [
        ("b", "b", None, "verified", True),
        ("b", None, None, "verified", True),
        ("other", "b", None, "verified", False),
        ("b", "other", None, "verified", False),
        ("other", "other", None, "verified", False),
        ("b", "b", "other", "verified", False),
        ("b", "b", None, None, False),
    ],
)
async def test_local_default_headers_cannot_choose_the_billing_scope(
    sent: str, echo: str | None, project: str | None, payer: str | None, paused: bool
) -> None:
    headers = {"x-should-retry": "false"}
    if echo is not None:
        headers.update({"openai-organization": "a", "openai-project": echo})
    rejection = response(429, "credit_balance_exhausted", **headers)
    replies = iter([rejection, response()])
    async with client(lambda _: next(replies)) as sdk:
        sdk = sdk.with_options(project=project, default_headers={"OpenAI-Organization": "a", "OpenAI-Project": sent})
        profile = Profile(sdk, "a", "b", "c", payer=payer)
        jobs = [Job(str(i), [[i]], profile, "pool") for i in (1, 2)]
        results = await QueueRunner("synthetic").run(jobs, workers=1)
        assert results["1"].attempts == 1
        if paused:
            assert results["1"].scope == results["2"].scope == Scope("payer", "verified", "a")
            assert results["2"].state == "paused" and results["2"].attempts == 0
        else:
            assert results["1"].state == "failed" and isinstance(results["1"].error, RateLimitError)
            assert results["2"].output and results["2"].output.data[0].embedding == [0.5]


@pytest.mark.parametrize("config", ["other endpoint", "credential alias", "override", "matching project", "hook"])
async def test_require_trusted_profile_before_any_send(tmp_path: Path, config: str) -> None:
    calls = []

    def reply(_req: httpx2.Request) -> httpx2.Response:
        calls.append(1)
        return denial()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(tmp_path / "billing.db"))
        if config == "other endpoint":
            sdk = sdk.with_options(base_url="https://untrusted.test/v1")
        elif config == "override":
            sdk = sdk.with_options(default_headers={"Authorization": "Bearer synthetic-other"})
        elif config == "matching project":
            sdk = sdk.with_options(default_headers={"OpenAI-Project": "b"})
        elif config == "hook":

            async def swap_key(request: httpx2.Request) -> None:
                request.headers["Authorization"] = "Bearer synthetic-other"

            sdk._client.event_hooks["request"].append(swap_key)
        profile = Profile(sdk, "a", "b", "synthetic-key" if config == "credential alias" else "c")
        with pytest.raises(ValueError, match="fixed OpenAI API key"):
            await runner.run([Job("1", [[1]], profile, "one-pool")])
        assert calls == []


async def test_ambient_credential_cannot_take_a_probe(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    matched = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        matched.append(req.headers.get("authorization") == "Bearer synthetic-a-b-c")
        return denial() if len(matched) == 1 else response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(tmp_path / "billing.db"))
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause
        probe = job(sdk, 2)
        with monkeypatch.context() as patch_env:
            patch_env.setenv("OPENAI_CUSTOM_HEADERS", "Authorization: Bearer synthetic-other")
            blocked = (await runner.run([probe], probe=pause))["2"]
            assert matched == [True]
            assert blocked.state == "failed" and blocked.attempts == 0
        result = (await runner.run([probe], probe=pause))["2"]
        assert result.output and result.output.data[0].embedding == [0.5]
        assert matched == [True, True]


@pytest.mark.parametrize(
    "code,scope",
    [("credit_balance_exhausted", Scope("payer", "b", "a")), ("project_spend_limit_exceeded", Scope("project", "b"))],
)
async def test_headerless_probe_can_confirm_a_different_scope(tmp_path: Path, code: str, scope: Scope) -> None:
    calls: list[int] = []
    cap = "api_key_spend_limit_exceeded"

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        if len(calls) == 1:
            return response(429, code)
        if len(calls) == 2:
            return response(429, cap)
        return httpx2.Response(200, json={"data": [{"index": 0, "object": "embedding", "embedding": [float(number)]}]})

    billing = SharedBilling(tmp_path / "billing.db")
    sender = QueueRunner("synthetic", billing=billing, max_attempts=1)
    other = QueueRunner("synthetic", billing=SharedBilling(billing.path))
    async with client(reply) as sdk:
        first, probe, peer = job(sdk, 1), job(sdk, 2), job(sdk, 3, key="other")
        failed = (await sender.run([first]))["1"]
        pause = billing.confirm_billing_issue(failed, before=billing.snapshot(first.profile)[scope], code=code)
        assert pause
        denied = (await sender.run([probe], probe=pause))["2"]
        assert denied.state == "failed" and isinstance(denied.error, RateLimitError) and denied.error.code == cap
        states = billing.snapshot(probe.profile)
        spent, key = states[scope], states[Scope("key", "c")]
        assert spent.probed and spent.code == code and key.code is None
        assert (await other.run([peer], probe=spent))["3"].attempts == 0

        key_pause = billing.confirm_billing_issue(denied, before=key, code=cap)
        assert key_pause and billing.confirm_change(spent)
        results = await other.run([first, peer], workers=1)
        assert results["1"].billing == key_pause and results["1"].attempts == 0
        assert results["3"].output and results["3"].output.data[0].embedding == [3.0]
        assert billing.confirm_change(key_pause)
        assert billing.confirm_billing_issue(denied, before=key, code=cap) is None
        results = await other.run([first, probe], workers=1)
        for name in ("1", "2"):
            output = results[name].output
            assert output and output.data[0].embedding == [float(name)]
        assert calls == [1, 2, 3, 1, 2]


@pytest.mark.parametrize("outcome", ["denied", "different scope", "503", "invalid", "wrong tenant", "wrong key"])
async def test_failed_probe_neither_retries_nor_unlocks(tmp_path: Path, outcome: str) -> None:
    wrong = response()
    wrong.headers["openai-organization"] = "wrong"
    replies = {
        "denied": denial(),
        "different scope": denial("organization"),
        "503": response(503),
        "invalid": httpx2.Response(200, json={"data": []}),
        "wrong tenant": wrong,
        "wrong key": response(),
    }
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        if len(calls) == 2 and outcome == "wrong key":
            req.headers["authorization"] = "Bearer synthetic-other"
        return denial() if len(calls) == 1 else replies[outcome]

    async with client(reply) as sdk:
        billing = SharedBilling(tmp_path / "billing.db")
        runner = QueueRunner("synthetic", billing=billing)
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause
        result = (await runner.run([job(sdk, 2)], probe=pause))["2"]
        assert result.state == ("paused" if outcome in ("denied", "different scope") else "unknown")
        if outcome == "different scope":
            assert result.billing and result.billing.scope.kind == "organization"
            assert billing.confirm_change(result.billing)
        current = (await runner.run([job(sdk, 3)]))["3"].billing
        assert current and current.scope == pause.scope
        assert (await runner.run([job(sdk, 4)], probe=current))["4"].attempts == 0
        assert calls == [1, 2]


async def test_cancelled_probe_remains_uncertain_after_funding(tmp_path: Path) -> None:
    sent = asyncio.Event()
    calls = []

    async def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        if number == 2:
            sent.set()
            await asyncio.Event().wait()
        return denial() if number == 1 else response()

    async with client(reply) as sdk:
        billing = SharedBilling(tmp_path / "billing.db")
        runner = QueueRunner("synthetic", billing=billing)
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause
        progress: dict[str, Result] = {}
        task = asyncio.create_task(runner.run([job(sdk, 2)], probe=pause, progress=progress))
        await asyncio.wait_for(sent.wait(), 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        with peer(billing.path, pause, race=True) as restarted:
            restarted.send("start")
            assert receive(restarted) == ("paused", 0, None)
        assert billing.confirm_change(pause)
        after = await runner.run([job(sdk, 2), job(sdk, 3)])
        assert after["2"].attempts == 0 and after["3"].state == "completed"
        assert progress["2"].state == "unknown"
        assert calls == [1, 2, 3]


async def test_cancel_before_dispatch_does_not_spend_probe(tmp_path: Path) -> None:
    replies = iter([denial(), response()])
    async with client(lambda _: next(replies)) as sdk:
        runner = QueueRunner("synthetic", billing=SharedBilling(tmp_path / "billing.db"))
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause
        progress: dict[str, Result] = {}
        async with runner.lock:
            task = asyncio.create_task(runner.run([job(sdk, 2)], probe=pause, progress=progress))
            await asyncio.sleep(0)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert progress["2"].state == "unsent"
        result = (await runner.run([job(sdk, 2)], probe=pause))["2"]
        assert result.output and result.output.data[0].embedding == [0.5]
