from __future__ import annotations

import json
import asyncio
import multiprocessing
from pathlib import Path
from contextlib import contextmanager, asynccontextmanager
from unittest.mock import patch
from collections.abc import Callable, Coroutine, Generator, AsyncGenerator
from multiprocessing.connection import Connection

import httpx2
import pytest

from openai import AsyncOpenAI
from examples.embedding_queue import Job, Scope, Result, Profile, QueueRunner, BillingState, SharedBilling
from tests.test_embedding_queue import response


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


def job(sdk: AsyncOpenAI, number: int, *, org: str = "a", project: str = "b", key: str = "c") -> Job:
    routed = sdk.with_options(organization=org, project=project, api_key=f"synthetic-{org}-{project}-{key}")
    return Job(str(number), [[number]], Profile(routed, org, project, key), "one-pool")


def denial(kind: str = "key") -> httpx2.Response:
    code = {
        "key": "api_key_spend_limit_exceeded",
        "project": "project_spend_limit_exceeded",
        "organization": "credit_balance_exhausted",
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
        return response() if decision == "funded" else denial()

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


@pytest.mark.parametrize("already_paused", [True, False])
async def test_old_reply_after_funding_cannot_pause_new_work(tmp_path: Path, already_paused: bool) -> None:
    path = tmp_path / "billing.db"
    billing = SharedBilling(path)
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        number = json.loads(req.content)["input"][0][0]
        calls.append(number)
        return denial() if number in (1, 3) else response()

    async with client(reply) as sdk:
        runner = QueueRunner("synthetic", billing=billing)
        with peer(path) as old:
            before = billing.snapshot(job(sdk, 1).profile)[Scope("key", "c")]
            if already_paused:
                current = (await runner.run([job(sdk, 1)]))["1"].billing
                assert current and not billing.confirm_change(before)
                before = current
            assert billing.confirm_change(before)
            old.send("denied")
            assert receive(old) == ("failed", 1, None)
        results = await runner.run([job(sdk, i) for i in range(2, 5)], workers=1)
        assert results["2"].output and results["2"].output.data[0].embedding == [0.5]
        assert results["3"].state == results["4"].state == "paused"
        assert calls == ([1, 2, 3] if already_paused else [2, 3])
        assert not billing.confirm_change(before)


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
        jobs = [job(sdk, i) for i in range(1, 5)]
        first = await QueueRunner("synthetic", billing=SharedBilling(path)).run(jobs, workers=1)
        assert [r.state for r in first.values()] == ["completed", "unknown", "paused", "paused"]
        pause = first["3"].billing
        assert pause is not None
        billing = SharedBilling(path)
        assert billing.confirm_change(pause)
        again = await QueueRunner("synthetic", billing=billing).run(jobs, workers=1)
        assert calls == [1, 2, 3, 3, 4]
        assert again["1"].attempts == again["2"].attempts == 0
        assert again["3"].state == again["4"].state == "completed"
        output = first["1"].output
        assert output and output.data[0].embedding == [0.5]
        assert first["2"].state == "unknown" and first["2"].error is not None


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
        assert (await runner.run([job(sdk, 100)]))["100"].state == "paused"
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
            "https://platform.openai.com/settings/organization/billing/overview",
        ]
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


@pytest.mark.parametrize("config", ["other endpoint", "credential alias", "override", "hook"])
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
        elif config == "hook":

            async def swap_key(request: httpx2.Request) -> None:
                request.headers["Authorization"] = "Bearer synthetic-other"

            sdk._client.event_hooks["request"].append(swap_key)
        profile = Profile(sdk, "a", "b", "synthetic-key" if config == "credential alias" else "c")
        with pytest.raises(ValueError, match="fixed OpenAI API key"):
            await runner.run([Job("1", [[1]], profile, "one-pool")])
        assert calls == []


@pytest.mark.parametrize("outcome", ["denied", "different scope", "503", "invalid", "wrong tenant"])
async def test_failed_probe_neither_retries_nor_unlocks(tmp_path: Path, outcome: str) -> None:
    wrong = response()
    wrong.headers["openai-organization"] = "wrong"
    replies = {
        "denied": denial(),
        "different scope": denial("organization"),
        "503": response(503),
        "invalid": httpx2.Response(200, json={"data": []}),
        "wrong tenant": wrong,
    }
    calls = []

    def reply(req: httpx2.Request) -> httpx2.Response:
        calls.append(json.loads(req.content)["input"][0][0])
        return denial() if len(calls) == 1 else replies[outcome]

    async with client(reply) as sdk:
        billing = SharedBilling(tmp_path / "billing.db")
        runner = QueueRunner("synthetic", billing=billing)
        pause = (await runner.run([job(sdk, 1)]))["1"].billing
        assert pause
        result = (await runner.run([job(sdk, 2)], probe=pause))["2"]
        assert result.state == {"503": "failed", "invalid": "unknown", "wrong tenant": "unknown"}.get(outcome, "paused")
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
