"""Share billing pauses across tasks that use the same Embeddings model.

Use this helper only if your queue handles temporary failures and retry
delays. Create one pool in a running asyncio event loop. Keep it across jobs.
Use a direct AsyncOpenAI client with a fixed API key, organization and project.
Pass `http_client=DefaultAsyncHttpx2Client(follow_redirects=False)` when
creating the client. The transport must send each request at most once.

    from openai.lib.embedding_billing import AsyncEmbeddingBilling, BillingIssue

    pool = AsyncEmbeddingBilling(model="text-embedding-3-small")
    worker = pool.bind(client, key_alias="search-key", verified_funding_source="search-balance")
    result = await worker.create(input=text, timeout=10)

Use one private alias per key in a project. Only reuse a funding
alias within an API organization if the jobs have the same payer and use the
same balance. Omit it if you cannot verify both. A project, credential or
response header cannot tell you who pays. Verify changes and rebind before
new work. Bind each client to the same pool. If replies use an organization
name, supply its independently verified `verified_organization_name` when
binding. The name must appear alongside the exact project ID.

A BillingIssue has fixed guidance and a private scope in `state.path`. Keep
the job. A missing `error` means the worker did not send it. A missing
`state.code` means the API denied the request without a stop instruction.
Only call `pool.confirm_issue(result)` after verifying the denial still
applies to that whole scope. Other errors propagate. Check for evidence of
processed work before resubmitting any failed request.

To resume, take `before = worker.snapshot()[kind]`, independently verify the
balance or cap changed for that scope, then call `pool.confirm_change(before)`.
If it returns False, verify again against a fresh snapshot. Without a verified
change, choose one unsent job and pass the current pause as `probe=before`.
Keep its result. The probe is a real, potentially billable call. An uncertain
outcome leaves the pause in place. The application owns delivery and requeueing.

If the probe finds a different billing limit, the original pause stays in
place and cannot be probed again. A matching denial for another known scope
without a retry directive returns an unconfirmed BillingIssue with the original
error. Verify that scope separately before calling `pool.confirm_issue`.

The pool lives in memory. It cannot coordinate separate processes or survive
a restart. It never changes the client's normal retry settings. To avoid
losing a received vector to cancellation, the helper schedules the client's
`on_call_finished` callback separately. It may run after `create` returns
and has only the remainder of the request timeout. Record receipts yourself.
"""

from __future__ import annotations

import math
import asyncio
from weakref import WeakKeyDictionary
from dataclasses import field, replace, dataclass

import anyio
import httpx2

from .. import AsyncOpenAI, RateLimitError, CallFinishedEvent, APIResponseValidationError, _retry
from ..types import CreateEmbeddingResponse
from .._types import Omit, omit

__all__ = ["AsyncEmbeddingBilling", "BillingIssue", "BillingState"]

_SCOPES = {
    "credit_balance_exhausted": "funding",
    "billing_not_active": "funding",
    "organization_spend_limit_exceeded": "organization",
    "project_spend_limit_exceeded": "project",
    "api_key_spend_limit_exceeded": "key",
}


def _complete(body: object, count: int, dimensions: int | Omit) -> bool:
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list) or len(rows) != count:
        return False
    missing = set(range(count))
    for row in rows:
        if not isinstance(row, dict):
            return False
        index, vector = row.get("index"), row.get("embedding")
        if type(index) is not int or index not in missing or not isinstance(vector, list) or not vector:
            return False
        if not isinstance(dimensions, int):
            dimensions = len(vector)
        if len(vector) != dimensions:
            return False
        if not all(type(v) in (float, int) and math.isfinite(v) for v in vector):
            return False
        missing.remove(index)
    return not missing


@dataclass(frozen=True, eq=False)
class BillingState:
    """A snapshot. Keep path private. A scope change invalidates older confirmations."""

    kind: str
    path: tuple[str, ...] = field(repr=False)
    code: str | None = None
    probed: bool = False


@dataclass(frozen=True, eq=False)
class BillingIssue:
    """An original billing denial, or an unsent job if error is None."""

    state: BillingState
    code: str
    error: RateLimitError | None = field(repr=False)

    @property
    def guidance(self) -> str:
        if self.state.kind == "funding":
            check = "Ask the project's billing administrator to verify who pays and which balance funds this request. "
            if self.code == "billing_not_active":
                return (
                    check + "Review the payer's payment details in Billing settings. If billing stays inactive, "
                    "contact support at https://help.openai.com/en/articles/6614161-how-can-i-contact-support"
                )
            return (
                check + "If that balance is depleted, add credits in the payer's Billing settings. "
                "See https://developers.openai.com/api/docs/guides/error-codes#api-errors"
            )
        return (
            f"Check the {self.state.kind} spend limit for the failed request. "
            "See https://developers.openai.com/api/docs/guides/spend-limits"
        )


class AsyncEmbeddingBilling:
    """Share this instance across workers on one event loop for one model.

    No remote billing checks or automatic retries. Keep the same instance until
    the work finishes. An in-memory pause cannot coordinate separate processes.
    """

    def __init__(self, *, model: str) -> None:
        self._model = model
        self._loop = asyncio.get_running_loop()
        self._states: dict[tuple[str, ...], BillingState] = {}
        self._candidates: WeakKeyDictionary[BillingIssue, _Worker] = WeakKeyDictionary()
        self._bindings: dict[tuple[str, ...], _Worker] = {}
        self._notifications: set[asyncio.Task[None]] = set()

    def _notify(self, observer: _retry.AsyncCallFinishedCallback, event: CallFinishedEvent, end: float) -> None:
        async def run() -> None:
            with anyio.move_on_after(max(0.0, end - self._loop.time())):
                await _retry.notify_async(observer, event)

        def finished(task: asyncio.Task[None]) -> None:
            self._notifications.discard(task)
            if not task.cancelled():
                # asyncio would otherwise log unhandled observer exceptions.
                task.exception()

        task = self._loop.create_task(run())
        self._notifications.add(task)
        task.add_done_callback(finished)

    def _check_loop(self) -> None:
        if asyncio.get_running_loop() is not self._loop:
            raise ValueError("Use billing workers on the event loop that created them")

    def bind(
        self,
        client: AsyncOpenAI,
        *,
        key_alias: str,
        verified_funding_source: str | None = None,
        verified_organization_name: str | None = None,
    ) -> _Worker:
        """Use fixed routing, a private key alias and a trusted transport with no retries.

        Only share a funding alias after independently verifying that the jobs
        use both the same payer and the same funding source. Omit it if unsure.
        Rebind after a change. Never derive an alias from a credential or header.
        """
        self._check_loop()
        org, project = client.organization, client.project
        if not org or not project:
            raise ValueError("Configure the verified API organization and project on the client")
        for name in (org, project, key_alias, verified_funding_source, verified_organization_name):
            if name is not None and (
                not name or not name.isprintable() or name.strip() != name or name == client.api_key
            ):
                raise ValueError("Use verified, non-secret routing information")
        paths = {"organization": (org,), "project": (org, project), "key": (org, project, key_alias)}
        if verified_funding_source is not None:
            paths["funding"] = (org, verified_funding_source)
        worker = _Worker(self, client, paths, verified_organization_name)
        worker._check_route(client)
        previous = self._bindings.get(paths["key"])
        if previous is not None:
            if previous._api_key != client.api_key:
                raise ValueError("Use a different key alias for each credential")
            if previous._paths == paths and previous._organization_name == verified_organization_name:
                worker._binding = previous._binding
        self._bindings[paths["key"]] = worker
        for kind, path in paths.items():
            self._states.setdefault((kind, *path), BillingState(kind, path))
        return worker

    def _change(self, before: BillingState, code: str | None) -> BillingState | None:
        self._check_loop()
        key = (before.kind, *before.path)
        if self._states.get(key) is not before:
            return None
        after = replace(before, code=code, probed=bool(code and before.code))
        self._states[key] = after
        return after

    def confirm_issue(self, issue: BillingIssue) -> BillingState | None:
        """Only after verifying this denial still affects every job on issue.state.path."""
        self._check_loop()
        worker = self._candidates.get(issue)
        if worker is None or not worker._current():
            return None
        return self._change(issue.state, issue.code)

    def confirm_change(self, before: BillingState) -> bool:
        """Take a snapshot before verifying a balance or cap change. If stale, verify again."""
        return self._change(before, None) is not None


class _Worker:
    def __init__(
        self,
        pool: AsyncEmbeddingBilling,
        client: AsyncOpenAI,
        paths: dict[str, tuple[str, ...]],
        organization_name: str | None,
    ) -> None:
        self._binding = object()
        self._pool = pool
        self._client = client
        self._api_key = client.api_key
        self._paths = paths
        self._organization_name = organization_name

    def _check_route(self, client: AsyncOpenAI) -> None:
        if (
            str(client.base_url) != "https://api.openai.com/v1/"
            or not client.api_key
            or (client.organization, client.project) != self._paths["project"]
            or client.api_key != self._api_key
            or client._api_key_provider is not None
            or client.workload_identity is not None
            or client._provider is not None
            or client._client.follow_redirects
            or client._client.auth is not None
            or any(client._client.event_hooks.values())
            or any(
                name.lower() in ("authorization", "host", "openai-organization", "openai-project")
                for name in (*client._custom_headers, *client._client.headers)
            )
        ):
            raise ValueError("Use a fixed OpenAI client with no redirects, routing overrides or HTTP hooks")

    def _current(self) -> bool:
        try:
            self._check_route(self._client)
        except ValueError:
            return False
        return self._pool._bindings[self._paths["key"]]._binding is self._binding

    def _matches(self, response: httpx2.Response) -> bool:
        request = response.request
        org, project = self._paths["project"]
        if (
            not self._current()
            or response.history
            or request.method != "POST"
            or str(request.url.copy_with(query=None)) != "https://api.openai.com/v1/embeddings"
            or request.headers.get_list("openai-organization") != [org]
            or request.headers.get_list("openai-project") != [project]
        ):
            return False
        # The SDK removes Authorization from errors.
        if response.is_success and request.headers.get_list("authorization") != [f"Bearer {self._api_key}"]:
            return False
        projects = response.headers.get_list("openai-project")
        organizations = response.headers.get_list("openai-organization")
        if projects and projects != [project]:
            return False
        if not organizations or organizations == [org]:
            return True
        # An organization name alone is ambiguous, even if independently verified.
        return projects == [project] and organizations == [self._organization_name]

    def snapshot(self) -> dict[str, BillingState]:
        """Read current snapshots before checking a private scope or billing change."""
        self._pool._check_loop()
        if not self._current():
            raise ValueError("The fixed routing or payer changed. Verify the configuration and rebind this worker.")
        return {kind: self._pool._states[(kind, *path)] for kind, path in self._paths.items()}

    async def create(
        self,
        *,
        input: str | list[str] | list[int] | list[list[int]],
        timeout: float,
        dimensions: int | Omit = omit,
        user: str | Omit = omit,
        probe: BillingState | None = None,
    ) -> CreateEmbeddingResponse | BillingIssue:
        """Send one Embeddings request at most once. Probe only with an unsent job.

        Keep the returned vector. Reconcile any uncertain outcome before
        resubmitting. A failed or uncertain probe requires a verified change.
        """
        if not isinstance(input, (str, list)) or not input or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Provide input and a finite positive timeout")
        count = 1 if isinstance(input, str) or isinstance(input[0], int) else len(input)
        dispatch = self.snapshot()
        if probe and (not probe.code or dispatch.get(probe.kind) is not probe):
            raise ValueError("Use the current pause from this worker")
        for state in dispatch.values():
            if state.code and (state is not probe or state.probed):
                return BillingIssue(state, state.code, None)
        events: list[CallFinishedEvent] = []
        observer = self._client._on_call_finished
        sender = self._client.with_options(max_retries=0, on_call_finished=events.append)
        # A client copy can pick up new environment headers. Check before claiming the probe.
        self._check_route(sender)
        if probe:
            # No await between checking all scopes and claiming the one probe.
            claimed = replace(probe, probed=True)
            self._pool._states[(probe.kind, *probe.path)] = dispatch[probe.kind] = claimed
        end = self._pool._loop.time() + timeout
        try:
            with anyio.fail_after(timeout):
                reply = await sender.embeddings.with_raw_response.create(
                    model=self._pool._model,
                    input=input,
                    dimensions=dimensions,
                    user=user,
                    encoding_format="float",
                    timeout=timeout,
                )
        except RateLimitError as error:
            # A transport can raise RateLimitError without receiving a 429.
            if not events or events[0].status_code != 429 or events[0].attempts_sent != 1:
                raise
            code = error.code
            before = dispatch.get(_SCOPES.get(code or "", ""))
            if not code or not before or not self._matches(error.response):
                raise
            body = error.response.json()
            expected = "billing_not_active" if code == "billing_not_active" else "insufficient_quota"
            if (
                not isinstance(body, dict)
                or not isinstance(body.get("error"), dict)
                or body.get("data") is not None
                or body.get("usage") is not None
                or error.type not in (None, expected)
            ):
                raise
            headers = error.response.headers
            if "retry-after" in headers or "retry-after-ms" in headers:
                raise
            if headers.get_list("x-should-retry") == ["false"]:
                after = self._pool._change(before, code)
                if after is None:
                    raise
                return BillingIssue(after, code, error)
            if "x-should-retry" in headers or (probe and before.kind == probe.kind):
                raise
            issue = BillingIssue(before, code, error)
            self._pool._candidates[issue] = self
            return issue
        else:
            output = reply.parse()
            if probe:
                body = reply.http_response.json()
                if not _complete(body, count, dimensions):
                    raise APIResponseValidationError(reply.http_response, body)
                if body.get("error") is None and self._matches(reply.http_response):
                    self._pool._change(dispatch[probe.kind], None)
            return output
        finally:
            # No cancellation point between receiving a vector and returning it.
            if observer and events:
                self._pool._notify(observer, events[0], end)
