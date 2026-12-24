# Python SDK examples

Explore how to use the OpenAI Python SDK: stream text, parse structured answers,
call functions, generate images and speech, or build browser and desktop agents.
Start with `demo.py` for a short text example, then choose a folder below to try
an interactive application. Each guide explains what you'll see and how it works.

Run `python examples/retries.py` from the checkout root to watch a simulated
429 and 503 recover. This example uses the SDK from this checkout and runs
without credentials or a network connection.

Use Python 3.10+ and this SDK version (3.61.0 or later). Each application folder
contains its own code and fixtures and can be copied independently after installing
the SDK. Helpers and guest build assets are components, not separate applications.
No example needs imports from another example folder.

The [Embeddings](#queue-embeddings-offline) and [Responses](#pace-responses-workers-offline)
queues require SDK 3.69.0 or later.

From the checkout root, install into a virtual environment:

```sh
python3 -m venv .venv-examples
. .venv-examples/bin/activate
python -m pip install -e '.[realtime,voice_helpers,bedrock]' rich Pillow
cd examples
python demo.py
```

For a copied folder, install `openai[realtime,voice_helpers,bedrock]>=3.61.0`
instead of `-e .`. Install only the extras your example uses. Browser and desktop
setup is documented in their folders. Export credentials in your shell; never
paste them into source files. Programs use `OPENAI_API_KEY` and optionally
`OPENAI_BASE_URL`. API calls consume credits. Examples send synthetic prompts;
use synthetic files for uploads and recordings too.

## Avoid replaying an audio request

The server may receive an upload even if you lose the reply. The SDK can
retry twice by default. Set `max_retries=0` for calls you can't safely
repeat. Run this offline example to see how many uploads reach the server.

```python
import httpx2
from openai import APIConnectionError, OpenAI

sends = []


def lose_reply(request: httpx2.Request) -> httpx2.Response:
    sends.append(len(request.content))
    raise httpx2.RemoteProtocolError("lost reply", request=request)


with OpenAI(
    api_key="synthetic-key",
    base_url="https://retry.test/v1",
    http_client=httpx2.Client(transport=httpx2.MockTransport(lose_reply), trust_env=False),
) as client:
    try:
        client.with_options(max_retries=0).audio.transcriptions.create(
            model="synthetic", file=("sample.wav", b"synthetic bytes", "audio/wav")
        )
    except APIConnectionError:
        assert len(sends) == 1
        print("The mock server received one upload. The outcome is unknown.")
```

Save a job ID before sending. If you lose the reply, check the saved result.
Pause if you can't verify the outcome. Redirects, token refreshes, gateways,
transports, and workers can still resend the request. The SDK's `call_id`
links [retry events](../README.md#observing-retries). It can't prevent duplicates.

- **Buffered audio or JSON.** If the download breaks after HTTP 200, the SDK
  can retry. `on_call_finished` may report no status.
- **Rate limits.** Stop on `x-should-retry: false`. A truncated 429 can hide
  that header from SDK 3.69.1 and 3.72.0 with HTTPX2 2.18.1. Honor
  `Retry-After` when a retry is safe.
- **Streaming speech.** With `audio.speech.with_streaming_response.create`,
  success means the stream opened. The SDK won't retry later read errors.
  Discard partial audio and don't restart playback automatically.
  For new apps, see [Realtime speech](realtime/speech.py).

Keep audio, transcripts, credentials, and raw exceptions out of logs.

## Recover from failed requests

Run these commands from `examples/`.

### Pace Responses workers offline

From the checkout root, run `python -m examples.responses_queue`. The
[example](responses_queue.py) simulates one rate-limit 429 and prints
`3 starts, 3 sends, 2 text results, 1 blocked`. It needs no API key. If you
copy it, install `openai>=3.69.0`. Keep `embedding_queue.py` and
`stateless_responses.py` beside it in the `examples` folder and run the
command from the parent folder.

- Share one `Pool` across workers on the same event loop. Submit competing
  jobs in one `run()` call. Each worker takes the first pending job that
  fits. Set the pool's request and token allowances for the window. Leave
  room for other traffic and shorter server limits. Separate processes must
  divide the allowance or send through one dispatcher. A pool in each
  process cannot coordinate them.
- Submit independent plain-text prompts as separate `Job` objects. Supply an
  [input estimate](https://developers.openai.com/api/docs/guides/token-counting)
  that includes message framing. The pool reserves one request and that
  estimate plus `max_output_tokens` before each attempt. This local budget
  can differ from the server's charge. Allow for reasoning in the output cap.
  An oversized job stays intact and blocked. Review the input and output
  cap or use a larger allowance. Splitting a conversation can change the answer.
- Use a fixed API key and a transport with retries and redirects disabled.
  The queue disables SDK retries and shares the delay after a recognized
  throttle. Each job gets at most three attempts by default. Set `timeout`
  in seconds for the entire submission. Retry only work you can safely resend.
  Another attempt can cost money. For other 429s, follow the
  [429 guide](https://developers.openai.com/api/docs/guides/rate-limits#handle-a-429-after-sdk-retries).
  Check [model availability](https://developers.openai.com/api/docs/guides/rate-limits#model-availability) if the model is inaccessible.
- Keep the original jobs, including their responses and errors. If the
  deadline expires, you can submit `unsent` jobs again. A completed job has
  final text. Check that your application received the result it needs.
  If a throttle also reports a response ID, output, usage or insufficient
  quota, the outcome stays `unknown`. Inspect the original `job.error`.
  Never replay completed or unknown work automatically.

For SDK-managed retries, [observe the planned waits](../README.md#observing-retries).
The queue manages its own waits, so they don't trigger `on_retry`. A planned
retry can be cancelled before a send. The queue records the reply before
calling `on_call_finished`. Cancellation or the deadline can interrupt the
callback. Retest after SDK upgrades because the queue uses private callback code.

### Queue embeddings offline

If you copied [the script](embedding_queue.py), install `openai>=3.69.0`.
Run `python embedding_queue.py` to simulate a 429. You should see
`Completed 2 jobs in 3 sends`.

The queue sets `max_retries=0`. It reserves one SDK call and its input
tokens per attempt. With workload identity, a token refresh after a 401
can trigger a second send. For a strict limit with an API key, disable
redirects and transport retries too.

Use one `QueueRunner` for workers that share rate limits. Give their jobs
the same `rate_scope`. Workers reserve requests and tokens before sending
and share retry delays. Submit competing jobs in one `run()` call. Separate
calls share limits, but smaller jobs can use up each refill before a larger
job starts. Tokenize inputs for the runner's model. Set the runner's
`deadline` in seconds. The clock starts at pickup. It covers the wait and the call.

Use consistent local names for the organization, project, and key in each
`Profile`. If those names differ from the account IDs, set `organization`
and `project` on the client. Without shared billing, routing headers in
`default_headers` must match those IDs. Shared billing prohibits these
overrides. Keep credentials out of names. Retest after SDK upgrades because
the queue uses private SDK code.

For `credit_balance_exhausted` and `billing_not_active`, set `Profile.payer`
only after you verify who pays and which funding source each job uses.
Within the API organization, give jobs the same payer alias only if both
match. Omit it if either is unknown or can change. An automatic funding pause
requires a trusted 429 with `x-should-retry: false`. Without that signal,
the queue can retry. If the payer is unknown or the organization or project
headers conflict with the profile, a funding stop ends only that job.

**Split independent jobs.** `run()` checks the whole submission before sending.
If one input is too large, the queue sends nothing. For independent jobs, use
`prepare_jobs()` before the first send. It splits each job between whole
inputs. If any input cannot fit, it holds back that entire job for correction.

To try this offline, replace `results = await runner.run(jobs)` in `main()`
with the following code. Give each original job a unique local name.

```python
drafts = [
    Job("pair", [[1, 2], [3, 4]], profile, "demo/embeddings"),
    Job("long", [[1, 2, 3, 4]], profile, "demo/embeddings"),
    Job("peer", [[5]], profile, "demo/embeddings"),
]
parts, blocked = prepare_jobs(drafts, runner.token_limit)
progress = {}
jobs = [part for group in parts.values() for part in group]
results = await runner.run(jobs, progress=progress)
completed = sum(all(results[p.name].state == "completed" for p in group) for group in parts.values())
print(f"Completed {completed} of {len(drafts)} jobs. Blocked {len(blocked)}.")
return
```

Run `python embedding_queue.py`. Two of the three jobs complete.
`blocked["long"]` explains why the four-token input exceeds the demo budget.
Keep the original drafts, errors, parts, and progress. To recover the vectors
for `"pair"`, read its parts in order and sort each part's `output.data` by
`index`. After a partial result, check each part's state below. Keep the
prepared jobs for retries. Preparing a different set of drafts can change
the names of extra parts. Never replay a completed part.

To keep results after cancellation, replace the `runner.run` line in `main()`.
Use a fresh dictionary for each run.

```python
progress = {}
results = await runner.run(jobs, progress=progress)
```

Check each job's `state`. The SDK can report success before the queue
validates the vectors.

| State | What to do |
| --- | --- |
| `completed` | Keep the vectors. |
| `unsent` | Schedule the job. No request started. |
| `deferred` | Retry later. The server rejected the last request. |
| `failed` | Inspect the error. Honor any explicit retry stop. |
| `unknown` | Keep the original result. Check whether the request succeeded before retrying. |
| `paused` | Use the private `scope` to find and fix the billing issue. |

**One runner without shared billing.** Verify the billing change, then call
`runner.resume_after_billing_change(scope)`. Requeue only paused jobs.
The runner blocks a restart until all requests in that scope have a known outcome.

For example, suppose job `"0"` lost its reply and job `"1"` paused in the
same scope. Once you confirm that `"0"` finished, pass its original result.

```python
scope = progress["1"].scope
assert scope is not None
runner.resume_after_billing_change(scope, reconciled=[progress["0"]])
```

**Workers on one host.** Run `python embedding_queue.py --shared-billing`
to try two processes offline. Each runner uses `billing=SharedBilling(path)`
with the same private SQLite file. Rate budgets stay local. See
[`SharedBilling`](embedding_queue.py) for the routing and storage requirements.

For an automatic pause, use `pause = results[job.name].billing`.

If a job fails with a billing denial and no retry directive, you can confirm
a pause manually. Choose the scope from trusted configuration.

| Error code | Scope to verify |
| --- | --- |
| `credit_balance_exhausted` or `billing_not_active` | `Scope("payer", payer_alias, organization_alias)` |
| `organization_spend_limit_exceeded` | `Scope("organization", organization_alias)` |
| `project_spend_limit_exceeded` | `Scope("project", project_alias)` |
| `api_key_spend_limit_exceeded` | `Scope("key", key_alias)` |

Read `before = billing.snapshot(job.profile)[scope]`. Check the full
`before.path` privately with whoever manages billing for the project.
For a funding issue, check that the jobs still share a payer and funding
source. For a spend limit, select the right organization, project and key
before checking the enforced cap. Verify that every job in this scope
is still affected. If you can't verify that, leave the other jobs running.

Only after verification, pass the original failed result, snapshot and
confirmed error code to the same `SharedBilling` instance.

```python
pause = billing.confirm_billing_issue(results[job.name], before=before, code=verified_code)
```

`None` means this call didn't pause any jobs. The queue rejects mismatches
and changes recorded since the attempt. It can't detect unrecorded changes or
recall requests already sent. Keep the original job, progress and vectors.
If you have a pause, use `pause.path` to identify its scope privately.
Choose one way to resume.

- Read `before = billing.snapshot(job.profile)[pause.scope]`. Then verify
  a balance or cap change for that scope. Call `billing.confirm_change(before)`.
  If it returns `False`, read a new snapshot and verify again.
- Without a verified change, try one paused job with
  `trial = await runner.run([job], probe=pause)`. A complete result
  lifts the pause. Keep `trial[job.name].output` and don't send that job
  again. A failed or uncertain probe requires a verified change.

Requeue only known rejections or unsent jobs within their original deadlines.
Before marking a job `unsent`, make sure no worker can still send it and
no earlier attempt reached the service.

### Check Responses API outcomes

Export `OPENAI_API_KEY` and `OPENAI_MODEL`. Both examples use API credits.
Choose a Responses model that supports [encrypted reasoning](https://developers.openai.com/api/docs/guides/reasoning)
for the two-turn example.

Run `python stream_outcomes.py`. HTTP 200 only opens the stream.
The [reader](stream_outcomes.py) prints `completed` after a valid
`response.completed` event. Call `stop.set()` to cancel a read. Save any
billing pause across runs.

Run `python stateless_responses.py`. After two valid replies, it prints
`Second turn completed.` The [example](stateless_responses.py) disables
SDK retries. It keeps the first turn's output in order, including message
`phase` values. With `store=False`, reasoning items include
`encrypted_content` by default. The example also sets `include` for compatibility.

A refusal counts as a reply. Commentary or reasoning alone won't start
another turn. Keep history private. If you lose a reply, check the outcome
before repeating a turn.

## Programs in this folder

Run `python <filename>` from this folder. Files are not importable application
libraries: several intentionally execute immediately to keep the sample short.

| Programs | Purpose / prerequisites | Result |
| --- | --- | --- |
| `demo.py`, `async_demo.py`, `module_client.py` | Chat Completions | Generated text; sync/async/streaming variants |
| `streaming.py` | Sync and async Chat Completions streams | Chunk JSON for counting from 1 to 5 |
| `httpx2_client.py` | Explicit default transport | Generated text |
| `parsing.py`, `parsing_stream.py` | Pydantic + rich | Math solution, including −29/8 |
| `parsing_tools.py`, `parsing_tools_stream.py` | Pydantic function arguments | Parsed query or weather arguments; no real database/weather service |
| `responses_input_tokens.py` | Token counting | Positive input token count |
| `responses_websocket.py` | `realtime` extra | Completed hello/goodbye responses on the same lane |
| `agents_budget_warnings.py` | Existing Agents session (`OPENAI_AGENT_SESSION_ID`) | Typed budget warnings and final turn output |
| `picture.py`, `image_stream.py` | Image model access | `picture.png` or partial PNGs and `final_image.png` in the working directory |
| `speech_to_text.py [audio-file]` | Transcription; microphone and `voice_helpers` extra if file omitted | Transcript; microphone capture lasts 10 seconds |
| `uploads.py FILE [disk\|memory]` | Caller-supplied synthetic file; rich | Completed user-data upload; `--verify-and-delete` checks stored file metadata and deletes the remote file |
| `generate_file.sh [bytes]` | Bash, base64, head, truncate, mktemp | Private fixture directory, default 1 GiB; remove it after use |
| `azure.py`, `azure_ad.py` | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT_NAME`, `OPENAI_API_VERSION`; key or Azure identity | Chat completion JSON |
| `bedrock.py`, `bedrock_runtime.py` | AWS credentials + model access; `bedrock` extra | Responses / Runtime Chat Completions text |
| `mtls_httpx*.py` | Provisioned mTLS cert/key + API key | File listing through mTLS; use a synthetic test project |
| `x509_workload_identity*.py` | API key by default; provisioned workload identity for `OPENAI_AUTH_MODE=x509` | Generated greeting |

Azure API-key mode requires `AZURE_OPENAI_API_KEY`. Entra mode additionally needs
`azure-identity` installed and a configured Azure credential. API versions and
deployment names belong to your resource; the examples do not guess them.
Bedrock Runtime reads `AWS_REGION`/`AWS_DEFAULT_REGION`, `AWS_PROFILE`,
`BEDROCK_MODEL` (required), `BEDROCK_STREAM=1`, and `BEDROCK_AUTH=sigv4|bearer`.
`bedrock.py` separately requires `BEDROCK_RESPONSES_MODEL`.
Bearer mode requires `AWS_BEARER_TOKEN_BEDROCK`. Provider model IDs are not OpenAI
model IDs; select a deployment available in your AWS region.

mTLS requires `OPENAI_MTLS_CERTIFICATE_CHAIN`, `OPENAI_MTLS_PRIVATE_KEY`, and
optionally `OPENAI_MTLS_CA_BUNDLE` / `OPENAI_MTLS_PRIVATE_KEY_PASSWORD`.
X.509 mode also requires `OPENAI_IDENTITY_PROVIDER_ID`,
`OPENAI_SERVICE_ACCOUNT_ID`, and the appropriate `OPENAI_BASE_URL`.

### Check job inputs offline

Run this [example](check_job_inputs.py) from the repository root to check sample
requests without an API key or a network connection.

```sh
python examples/check_job_inputs.py
```

The demo prints one JSON warning per line. For example, `image_url_syntax`
at `/content/1/image_url/url` points to the second image. In the script,
replace `file:///synthetic.png` with `https://example.test/image.png`.
Run the demo again. The image warning disappears.

For other warnings, see `allowed` for suggestions and `source` for the guide.

For Responses, the example can warn about `/top_p` even when the value matches
your model's default. If the default suits your job, omit `top_p`.
Check the model guide before changing reasoning effort.

If you see `unverified_effort` at `/reasoning_effort`, the example can't confirm
that the model accepts `max` in Chat Completions. It still suggests `max` for
the same model in Responses. Change the effort only if it suits your job.

For Chat Completions, include `tools` or the legacy `functions` field in the
settings you check. If you omit `reasoning_effort`, include `messages`.

The checker inspects lists and tuples. It leaves iterators untouched.
If you see `unverified_tools`, convert the field's value to a list once.
Use the same list in `check_settings` and in the request.

When a function tool requires `reasoning_effort="none"`, the example suggests
only `none`. If the model doesn't support `none`, it flags `/tools` or
`/functions` and leaves `allowed` empty. To use reasoning with function tools,
[use the Responses API](https://developers.openai.com/api/docs/guides/migrate-to-responses#additional-differences).

To check your own inputs, copy the script and [job_input_rules.json](job_input_rules.json)
into the same folder as your code. Import the functions you need from `check_job_inputs`.

| Function | What it checks |
| --- | --- |
| `check_settings(model, settings)` | Model settings, such as `temperature` and reasoning effort. |
| `check_responses_request(body)` | A non-null top-level `prompt` field in a Responses request. [Migrate saved prompts](https://developers.openai.com/api/docs/guides/prompting/migrate-from-prompt-object). |
| `check_image_url(value)` | The URL format, without fetching the image. |
| `check_image_content(content)` | Image sources in one message's content list. |
| `lint_schema(schema)` | Common errors in strict schemas for Structured Outputs. |

Each function returns a list of warnings and leaves your inputs unchanged.
An empty list means the local rules found no issues. The API can still reject the request.

<details>
<summary>Update the rules</summary>

Check the linked guides, record the source revision, and increase `version` by one.
Keep `job_input_rules.json` identical to the Node example's `examples/client/job_input_rules.json`.
Use the same `tests/fixtures/job-inputs.json` in both repositories.
Run `python -m unittest tests.test_check_job_inputs` from the repository root.
Test the Node fixtures and run both demos.

</details>

### Check model access before starting a job

A model listing can't confirm that your job can use an endpoint. This
[example](check_job_access.py) tests a text classification job on the Responses API.

1. Set `OPENAI_API_KEY`, `OPENAI_PROJECT_ID` and `OPENAI_MODEL` to the job's key,
   project and exact model ID.
2. From the repository root, send one billable sample.

   ```sh
   python examples/check_job_access.py --live
   ```

3. Check that the label is `positive`. Use the token counts and
   [prices for your model and tier](https://developers.openai.com/api/docs/pricing)
   to estimate cost. Type `run` to send two more billable requests with the same
   settings. Press Ctrl-C to leave the queue untouched.

The example disables retries and sets `max_output_tokens=256`. Reasoning can
use the entire budget before the model returns a label.

If an alias resolves to a different ID, choose the exact ID before paying for
another check. A 404 alone doesn't confirm retirement. After a timeout, check
whether the request ran before retrying.

For your own job, test a representative input, endpoint, tools and settings.
Repeat the check when the model, project or key changes.

## Applications

- [Responses](responses/README.md): structured output, background, WebSocket and multi-agent examples.
- [Realtime](realtime/README.md): text conversation, speech WAV, microphone TUI and Azure.
- [Live](live/README.md): paced audio transcripts and offline transcript grouping.
- [Browser reader](browser/README.md): answer questions from a synthetic local guide.
- [Browser booking](browser-use-demo/README.md): approval and verified local form submission.
- [Computer desktop](computer-desktop/README.md): isolated browser/editor task with saved-record verification.

## Model choices and removals

Reviewed December 1, 2026 against the [model catalog](https://developers.openai.com/api/docs/models)
and [deprecation schedule](https://developers.openai.com/api/docs/deprecations).
Models are specified directly in the scripts. Text examples use `gpt-6.2-sol`;
Chat Completions function-tool examples use `gpt-6-luna` with
`reasoning_effort="none"` for endpoint compatibility. Images use
`gpt-image-2.6-flare` and transcription uses `gpt-transcribe`.
The [Responses recovery examples](#check-responses-api-outcomes) use `OPENAI_MODEL`.

Removed `video.py`: Videos/Sora shut down September 24, 2026, without a direct
replacement. Replaced the deprecated `audio.py` / `text_to_speech.py` Speech API
workflow with `realtime/speech.py` and file-based `speech_to_text.py`.
Realtime speech requires a WebSocket workflow, not a model substitution at the
Speech endpoint. `picture.py` now saves image bytes rather than expecting a
DALL-E URL. Azure and Bedrock deployment IDs remain provider-specific.

## Queue Flex requests offline

Run `python flex_queue.py` from `examples/`. The [queue](flex_queue.py)
runs job 1 while job 0 waits for capacity. It prints results in input order.

```text
job=0 state=completed attempts=2
job=1 state=completed attempts=1
```

This example and the background example use a mock server. They need no
credentials or network access. Both set `max_retries=0`.

Pass `run_flex` one `AsyncOpenAI` client, one Flex model, and nonempty text
inputs you can safely resend. Use a separate queue for each billing profile.
The queue stays on Flex and retries only known capacity errors. It honors
server delays and adds jitter. By default, each job gets up to three SDK
calls and all jobs share a 60-second deadline. `attempts` counts SDK calls.
A credential refresh or a transport retry can send another HTTP request.

The queue uses Responses by default. For Chat Completions, use
`await run_flex(client, model, texts, api="chat", budget_seconds=remaining)`.
Set `remaining` to the seconds left before your deadline. Each text becomes
one user message. A five-minute server delay needs more than 300 seconds
to allow for jitter and the next call. Use this queue as your only retry loop.

The queue runs in memory and returns all results together. To read
finished jobs while others wait or to keep results after cancellation,
pass a fresh empty list as `progress`. Save it before exiting. Calling
`run_flex` again resets the deadline and attempt count. If you requeue a job, track its
original deadline, remaining attempts and earliest retry time outside the
queue. If you receive `Retry-After: 300` with 60 seconds left, don't retry
that job. Other ready jobs can still run.

| State | What to do |
| --- | --- |
| `completed` | Check `result.response` or `result.chat_completion` for the expected result or a refusal. Confirm receipt before counting the job as complete. |
| `paused` | Fix billing before resubmitting. |
| `deferred` | Retry only if attempts remain and the full wait and next call fit before the original deadline. |
| `failed` | Inspect the error or incomplete reply. |
| `unknown` | Check whether the request succeeded before retrying, even after cancellation. |

## Move deferrable work to discounted background Responses

From `examples/`, run either command to simulate a restart offline.

```sh
python background_discounted.py --window 2h
python background_discounted.py --window 8h
```

Each run prints `queued: pending`, `in_progress: pending`, then
`completed: terminal success`.

### Choose a window

The [background guide](https://developers.openai.com/api/docs/guides/background#use-discounted-completion-windows)
lists discounts of 30% for `2h` and 40% for `8h` on Standard model token
rates. The window starts when the API accepts the job. Jobs can take longer.

Check three things before passing `consent=True` to [`submit`](background_discounted.py).

1. Move Chat Completions requests to Responses. Check that your project
   and model support the window.
2. Get approval for the tier, price, and window. Discounted Standard can
   cost more than Flex.
3. Check capacity and retention. Input tokens count against the shared Batch
   and Background limit at submission. The service stores response data
   temporarily even with `store=False`.

`submit` sets `service_tier="default"` (Standard), `background=True`,
`stream=False`, and `background_options={"completion_window": window}`.
It never switches models, tiers, or windows on error.

### Recover a background job

Use one private checkpoint file per job and one worker per file. `submit` creates
the file before sending, then saves the response ID and status. If the ID
is missing, verify the original outcome. Don't delete the file to retry.

Call `await resume(client, checkpoint)` to check the saved ID once.

- For `queued` or `in_progress`, check again later.
- Only `completed` without errors or incomplete details means success.
- For `failed`, `incomplete`, or `cancelled`, stop and inspect the details privately.
- For `unknown`, check the original response. If the ID or a final status
  changes, `resume` raises `ValueError` and keeps the original checkpoint.

Stopping the worker leaves the job running. To cancel it, call
`await resume(client, checkpoint, cancel=True)`. Check the saved ID again
if the outcome is unclear.

Local checkpoints can't prevent server duplicates. In production, use a
transactional job store.

## Check callbacks after an SDK upgrade

Both examples use private SDK hooks. A deadline or cancellation can interrupt
`on_call_finished`. The callback can report success even if a checkpoint
write fails. Check the file before resuming.

After an upgrade, run both tests from the checkout root in the
[development environment](../CONTRIBUTING.md#with-uv).

```sh
python -m pytest tests/test_flex_queue.py
python -m pytest tests/test_background_discounted.py
```

## Tests

Run the offline checks from `examples/` with SDK 3.69.0 or later.
You don't need API credentials.

```sh
python test_examples.py -v
```

Live program checks (real subprocesses, real APIs, no mock responses):

```sh
python test_examples.py --live core -v
python test_examples.py --live recovery -v  # Set OPENAI_MODEL for encrypted reasoning.
python test_examples.py --live realtime audio images -v
python test_examples.py --live browser -v
```

`--live` selects which groups make real API calls. Without it, only offline
checks run. Additional groups: `uploads`, `websocket`, `multi_agent`, `live`, `azure`, `bedrock`,
`mtls`, `x509`, `desktop`, `azure_realtime`, `decisions`. Only opt into groups for which you have provisioned
access. For desktop tests, also pass `--runtime-dir /absolute/path/to/provisioned-runtime`.
Tests run sequentially, copy each program's folder to a temporary directory,
validate actual output/files, and remove local artifacts. Failure output is
withheld to avoid leaking credentials or sensitive API diagnostics. A requested
group failing authentication, access, or a dependency is a failure, not a skip.
Tests for unselected groups are explicitly skipped. Do not run credentialed
checks on untrusted code. Microphone playback and desktop provisioning still need suitable hardware.
Local browser/desktop exercises use simulated model replies; select their live
groups to test a real model.
