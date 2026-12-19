from __future__ import annotations

import json
import asyncio

import httpx2
import pytest

from openai import AsyncOpenAI, RateLimitError
from examples.embedding_queue import Profile
from examples.responses_queue import Job, Pool
from tests.test_responses_queue import answer


def client(transport: httpx2.MockTransport) -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key="synthetic",
        base_url="https://api.openai.com/v1",
        organization="org",
        project="project",
        http_client=httpx2.AsyncClient(transport=transport, trust_env=False),
    )


@pytest.mark.parametrize(
    "evidence,kind",
    [({"id": "resp_demo"}, None), ({"usage": {}}, None), ({"output": []}, None), ({}, "tokens")],
)
async def test_conflicting_billing_reply_stays_unknown(evidence: dict[str, object], kind: str | None) -> None:
    first, peer = Job("first", 1, 16), Job("peer", 1, 16)
    body = {"error": {"code": "credit_balance_exhausted", "type": kind}, **evidence}
    sends: list[str] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        text = json.loads(request.content)["input"]
        sends.append(text)
        if text == "first":
            return httpx2.Response(429, json=body, headers={"x-should-retry": "false"})
        return answer(text)

    async with client(httpx2.MockTransport(reply)) as sdk:
        pool = Pool(5, 100)
        profile = Profile(sdk, "org", "project", "key", payer="source")
        for _ in range(2):
            await pool.run(sdk, "mock", [first, peer], profile=profile, workers=1, timeout=2)
    assert first.state == "unknown" and isinstance(first.error, RateLimitError)
    assert first.error.response.json() == body
    assert peer.response and peer.response.output_text == "peer"
    assert sends == ["first", "peer"]


@pytest.mark.parametrize(
    "code,kind",
    [
        ("credit_balance_exhausted", "payer"),
        ("billing_not_active", "payer"),
        ("organization_spend_limit_exceeded", "organization"),
        ("project_spend_limit_exceeded", "project"),
        ("api_key_spend_limit_exceeded", "key"),
    ],
)
async def test_pause_applies_to_only_the_verified_path_and_change_restores_unsent_work(
    code: str, kind: str, capsys: pytest.CaptureFixture[str]
) -> None:
    first, held, peer = [Job(name, 1, 16) for name in ("first", "held", "peer")]
    sends: list[str] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        text = json.loads(request.content)["input"]
        sends.append(text)
        if text == "first":
            return httpx2.Response(429, headers={"x-should-retry": "false"}, json={"error": {"code": code}})
        return answer(text)

    async with client(httpx2.MockTransport(reply)) as sdk:
        pool = Pool(3, 51)
        a = Profile(sdk, "org", "project", "key", payer="private-source")
        # Reused local aliases under another parent must not collide.
        other = sdk.with_options(organization="other", api_key="other-synthetic")
        b = Profile(other, "other", "project", "key", payer="private-source")
        await pool.run(sdk, "mock", [first, held], workers=1, timeout=2, profile=a)
        pause = first.billing
        assert pause and pause.scope.kind == kind and pause.code == code
        assert held.state == "unsent" and held.billing == pause and held.attempts == 0
        assert first.state == "rejected" and isinstance(first.error, RateLimitError)
        notice = capsys.readouterr().out
        assert "https://" in notice and "private-source" not in notice
        await pool.run(other, "mock", [peer], timeout=2, profile=b)
        assert peer.response and peer.response.output_text == "peer"
        assert pool.confirm_change(pause)
        await pool.run(sdk, "mock", [first, held], timeout=2, profile=a)
        assert held.response and held.response.output_text == "held"
        assert sends == ["first", "peer", "held"]


@pytest.mark.parametrize(
    "payer,headers",
    [
        (None, {"x-should-retry": "false"}),
        ("verified", {"x-should-retry": "false", "openai-project": "different"}),
        ("verified", {"retry-after": "120"}),
        ("verified", {"x-should-retry": "true"}),
    ],
)
async def test_no_pause_from_unknown_funding_route_conflict_or_retry_hint(
    payer: str | None, headers: dict[str, str]
) -> None:
    first, peer = Job("first", 1, 16), Job("peer", 1, 16)
    code = "credit_balance_exhausted"

    def reply(request: httpx2.Request) -> httpx2.Response:
        text = json.loads(request.content)["input"]
        if text == "first":
            return httpx2.Response(429, headers=headers, json={"error": {"code": code}})
        return answer(text)

    async with client(httpx2.MockTransport(reply)) as sdk:
        pool = Pool(2, 40)
        profile = Profile(sdk, "org", "project", "key", payer=payer)
        await pool.run(sdk, "mock", [first, peer], workers=1, timeout=2, profile=profile)
        assert first.state == "rejected" and first.attempts == 1 and first.billing is None
        assert peer.response and peer.response.output_text == "peer"


async def test_confirm_current_issue_only_and_probe_once_across_projects_on_the_same_source() -> None:
    stale, fresh, probe, peer = [Job(name, 1, 16) for name in ("stale", "fresh", "probe", "peer")]
    code = "billing_not_active"
    sent = asyncio.Event()
    finish = asyncio.Event()

    async def reply(request: httpx2.Request) -> httpx2.Response:
        text = json.loads(request.content)["input"]
        if text in ("stale", "fresh"):
            return httpx2.Response(429, json={"error": {"code": code}})
        if text == "probe":
            sent.set()
            await finish.wait()
        return answer(text)

    async with client(httpx2.MockTransport(reply)) as sdk:
        pool = Pool(4, 100)
        a = Profile(sdk, "org", "project", "key", payer="source")
        other = sdk.with_options(project="another", api_key="other-synthetic")
        b = Profile(other, "org", "another", "different-key", payer="source")
        await pool.run(sdk, "mock", [stale], timeout=2, profile=a)
        before = stale.billing
        assert before and before.code is None and pool.confirm_change(before)
        assert pool.confirm_billing_issue(stale, before=before, code=code) is None
        await pool.run(sdk, "mock", [fresh], timeout=2, profile=a)
        current = fresh.billing
        assert current
        assert pool.confirm_billing_issue(stale, before=current, code=code) is None
        assert pool.confirm_billing_issue(fresh, before=current, code="credit_balance_exhausted") is None
        pause = pool.confirm_billing_issue(fresh, before=current, code=code)
        assert pause and not Pool(4, 100).confirm_change(pause)
        await pool.run(other, "mock", [peer], timeout=2, profile=b)
        assert peer.billing == pause and not peer.attempts

        task = asyncio.create_task(pool.run(sdk, "mock", [probe], profile=a, probe=pause, timeout=2))
        await asyncio.wait_for(sent.wait(), 2)
        await pool.run(other, "mock", [peer], profile=b, probe=pause, timeout=2)
        finish.set()
        await task
        assert probe.response and probe.response.output_text == "probe"
        assert not peer.attempts and not pool.confirm_change(pause)
        await pool.run(other, "mock", [peer], timeout=2, profile=b)
        assert peer.response and peer.response.output_text == "peer"


@pytest.mark.parametrize("outcome", ["throttle", "conflict", "lost", "incomplete"])
async def test_uncertain_or_unmatched_probe_keeps_hold_and_any_received_text(outcome: str) -> None:
    first, probe, peer = [Job(name, 1, 16) for name in ("first", "probe", "peer")]
    sends: list[str] = []

    def reply(request: httpx2.Request) -> httpx2.Response:
        text = json.loads(request.content)["input"]
        sends.append(text)
        if text == "first":
            return httpx2.Response(
                429, headers={"x-should-retry": "false"}, json={"error": {"code": "project_spend_limit_exceeded"}}
            )
        if text == "probe":
            if outcome == "throttle":
                return httpx2.Response(
                    429, headers={"retry-after-ms": "1"}, json={"error": {"code": "rate_limit_exceeded"}}
                )
            if outcome == "lost":
                raise httpx2.ReadError("lost reply")
            if outcome == "incomplete":
                return answer(text, status="incomplete")
            result = answer(text)
            result.headers["openai-project"] = "different"
            return result
        return answer(text)

    async with client(httpx2.MockTransport(reply)) as sdk:
        pool = Pool(3, 60)
        profile = Profile(sdk, "org", "project", "key")
        await pool.run(sdk, "mock", [first], timeout=2, profile=profile)
        assert first.billing
        await pool.run(sdk, "mock", [probe], profile=profile, probe=first.billing, timeout=2)
        if outcome == "conflict":
            assert probe.response and probe.response.output_text == "probe"
        active = pool.snapshot(profile)["project"]
        await pool.run(sdk, "mock", [peer], profile=profile, probe=active, timeout=2)
        assert peer.attempts == 0 and active.probed and pool.confirm_change(active)
        await pool.run(sdk, "mock", [first, probe, peer], profile=profile, timeout=2)
        assert peer.response and peer.response.output_text == "peer"
        assert sends == ["first", "probe", "peer"]


async def test_in_flight_result_survives_and_a_late_denial_cannot_undo_a_change() -> None:
    accepted, first, stale, later = [Job(name, 1, 16) for name in ("accepted", "first", "stale", "later")]
    sent = asyncio.Event()
    finish = asyncio.Event()

    async def reply(request: httpx2.Request) -> httpx2.Response:
        text = json.loads(request.content)["input"]
        if text == "accepted":
            sent.set()
            await finish.wait()
        if text in ("first", "stale"):
            if text == "stale":
                assert pool.confirm_change(pool.snapshot(profile)["payer"])
            return httpx2.Response(
                429, headers={"x-should-retry": "false"}, json={"error": {"code": "credit_balance_exhausted"}}
            )
        return answer(text)

    async with client(httpx2.MockTransport(reply)) as sdk:
        pool = Pool(4, 100)
        profile = Profile(sdk, "org", "project", "key", payer="source")
        task = asyncio.create_task(pool.run(sdk, "mock", [accepted], profile=profile, timeout=2))
        await asyncio.wait_for(sent.wait(), 2)
        await pool.run(sdk, "mock", [first], profile=profile, timeout=2)
        finish.set()
        await task
        assert accepted.response and accepted.response.output_text == "accepted"
        assert first.billing and pool.confirm_change(first.billing)
        await pool.run(sdk, "mock", [accepted, stale, later], workers=1, profile=profile, timeout=2)
        assert accepted.attempts == 1 and stale.state == "rejected"
        assert later.response and later.response.output_text == "later"


@pytest.mark.parametrize("named_denial", [True, False])
async def test_verified_organization_name_and_project_match_denials_and_probe_text(named_denial: bool) -> None:
    first, probe, held = [Job(name, 1, 16) for name in ("first", "probe", "held")]

    def reply(request: httpx2.Request) -> httpx2.Response:
        text = json.loads(request.content)["input"]
        if text == "first":
            result = httpx2.Response(
                429, headers={"x-should-retry": "false"}, json={"error": {"code": "credit_balance_exhausted"}}
            )
        else:
            result = answer(text)
        result.headers["openai-organization"] = "name" if named_denial or text != "first" else "org"
        result.headers["openai-project"] = "project"
        return result

    async with client(httpx2.MockTransport(reply)) as sdk:
        pool = Pool(3, 60)
        profile = Profile(sdk, "org", "project", "key", payer="source", organization_name="name")
        await pool.run(sdk, "mock", [first, held], profile=profile, workers=1, timeout=2)
        assert first.billing and held.attempts == 0
        await pool.run(sdk, "mock", [probe], profile=profile, probe=first.billing, timeout=2)
        assert probe.response and probe.response.output_text == "probe"
        await pool.run(sdk, "mock", [held], profile=profile, timeout=2)
        assert held.response and held.response.output_text == "held"
