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

The [embedding queue](#recover-from-failed-requests) and its offline test
require SDK 3.69.0 or later.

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

If repeating an audio request could duplicate work, set `max_retries=0` on
that call to disable the SDK retry loop. By default, the loop can send a
replayable request up to three times after connection failures.

This offline example uses synthetic bytes and a mock receiver. The receiver
gets the entire upload and drops the connection before returning any headers.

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
        print("The fixture received one upload. The outcome is unknown.")
```

Record your own job ID before sending. Check for a saved result before
submitting the work again. If you cannot verify the outcome, pause the job.
A redirect or token refresh can still resend a request. Check the transport,
gateway and worker settings too. The SDK's `call_id` links
`on_retry` and `on_call_finished` events locally. It cannot prevent a
duplicate on the server. Keep audio, transcripts, credentials and full
exceptions out of logs.

If a 200 response breaks while the client buffers speech or a JSON transcript,
the SDK can retry. Its `on_call_finished` callback can report no status even though
the HTTP client saw headers. A complete 429 with `x-should-retry: false`
stops retries. In Python SDK 3.69.1 with HTTPX2 2.18.1, a truncated error
body can prevent the SDK from seeing that instruction. If you can safely make a new
request, honor any `Retry-After` delay. Never retry an explicit stop.

For existing Speech calls, `audio.speech.with_streaming_response.create`
reports success when it hands you the stream. Reading it can still fail after
the first bytes. The SDK does not resend that call on a read failure. Mark the
audio incomplete and avoid restarting playback automatically. For new speech
applications, see [Realtime speech](realtime/speech.py).

## Recover from failed requests

The embedding queue uses `CallFinishedEvent`, available in SDK 3.69.0 or later.
If you copied the example, install the SDK in your virtual environment with
`python -m pip install 'openai>=3.69.0'`.

Run `python examples/embedding_queue.py` from the checkout root. The offline
example prints `Completed 2 jobs in 3 sends`. Its workers reserve requests
and tokens before dispatch and share a cooldown after a temporary throttle.
The queue owns the retry budget, so it disables SDK retries.

The queue uses private SDK interfaces. It reads `_on_call_finished` and calls
`_retry.notify_async` to forward the client's completion callback. It also
uses `_exceptions.SubjectTokenProviderError` to recognize failures before
dispatch. Retest these paths when you upgrade the SDK.

For real work, create a `Profile` with your configured client and local aliases
for its organization, project, and API key. Give each job the matching profile
and a name for its shared rate limit. Use the same alias wherever workers
share a scope. Keep credentials out of aliases. Pass the selected embedding
model to `QueueRunner` and tokenize each input for that model.

Use one `QueueRunner` for the workers that share these limits. When a worker
is free, it favors pools that can send now. Set `QueueRunner.deadline` in
seconds. It covers the time from pickup through the capacity wait and API
call. Measure the time before pickup separately.

Pass a fresh dictionary for each run. Keep it if you might cancel and reuse
the runner. Without it, you can lose the records you need to resolve a
billing pause after cancellation.

```python
progress = {}
await runner.run(jobs, progress=progress)
```

Keep completed outputs. `unsent` jobs never started. A `deferred` job has a
known rejection. Each input index needs one nonempty vector of finite numbers.
The vectors can arrive in any order. An unusable result, a timeout, or a
disconnect after a send can leave the outcome `unknown`. Check whether the
job finished before you consider another send.

For large batches, allow for the cost of decoding the JSON twice. The queue
checks the raw coordinates before the SDK parses the typed response.
The `on_call_finished` callback can report success even if the vectors are
unusable. Count completed jobs from the entries in `progress` whose `state`
is `completed`.

A confirmed billing denial pauses the affected organization, project, or key.
The notice links to settings. Use the paused result's `scope` to identify the
local account privately. Verify the balance or cap change and wait for earlier
sends in that scope to settle. Then call `runner.resume_after_billing_change(scope)`
and requeue only the paused jobs.

If a job has an unknown outcome, keep its original result. For example, if
you independently confirm that `job-1` completed and `job-2` is paused in the
same scope, release the pause like this. Do not send `job-1` again.

```python
scope = progress["job-2"].scope
assert scope is not None
runner.resume_after_billing_change(scope, reconciled=[progress["job-1"]])
```

The runner raises `RuntimeError` if another matching request is still in
flight or unresolved. Keep a record of unknown outcomes even if the run
ends. For multiple processes, persist jobs, pauses, and recovery decisions
and coordinate reservations in shared storage. Before you reset a job to
`unsent`, verify that its previous worker cannot send it and that no earlier
attempt reached the service.

The next two programs make API calls and consume credits. Set `OPENAI_API_KEY`
and set `OPENAI_MODEL` to a Responses model your project can use that supports
[encrypted reasoning](https://developers.openai.com/api/docs/guides/reasoning).
From the checkout root, run either program.

- `python examples/stream_outcomes.py` prints the stream outcome. Connect your
  stop button to the example's event to cancel a read. An HTTP success can
  still end in a failed or interrupted stream. For a `response.completed`
  event, the example checks for a nonempty response ID and an output list.
  A conflicting status, an error, or incomplete details signal failure.
  The example keeps any error code. Track the stream outcome separately
  and keep a billing pause across scheduled runs.
- `python examples/stateless_responses.py` sends two text requests with
  storage disabled. It passes the full first output to the second request
  in order. A refusal counts as a reply. Reasoning and intermediate
  commentary alone do not. The example keeps each assistant message's
  `phase`. It accepts `final_answer` or a missing or null phase as a reply.
  An unknown phase on the first turn stops the next request.
  A reasoning item can omit `status` and `content`. If present, the example
  requires `status` to be `completed` and `content` to be an array. It stops
  on `null` in either field.
  Each reasoning item in the history must include its original
  `encrypted_content`. The example checks both turns for errors, incomplete
  responses, and malformed messages. It skips the follow-up if the first
  check fails. This text example accepts only messages and reasoning items.
  Parsed responses and tool results may need additional input normalization.
  The `two_turns` helper disables SDK retries for both requests without
  changing your client's retry settings. If you lose a reply, check whether
  the turn completed before sending it again.
  The command reports the outcome without printing history or API errors.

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
The two [recovery examples](#recover-from-failed-requests) that call the
Responses API read the model from `OPENAI_MODEL`.

Removed `video.py`: Videos/Sora shut down September 24, 2026, without a direct
replacement. Replaced the deprecated `audio.py` / `text_to_speech.py` Speech API
workflow with `realtime/speech.py` and file-based `speech_to_text.py`.
Realtime speech requires a WebSocket workflow, not a model substitution at the
Speech endpoint. `picture.py` now saves image bytes rather than expecting a
DALL-E URL. Azure and Bedrock deployment IDs remain provider-specific.

## Tests

Run the offline checks from `examples/` without API credentials. The
embedding queue check requires SDK 3.69.0 or later.

```sh
python test_examples.py -v
```

Live program checks (real subprocesses, real APIs, no mock responses):

```sh
python test_examples.py --live core -v
python test_examples.py --live recovery -v  # Also set OPENAI_MODEL as described above.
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
