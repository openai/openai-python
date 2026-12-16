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
No model environment variables are needed for the OpenAI examples.

Removed `video.py`: Videos/Sora shut down September 24, 2026, without a direct
replacement. Replaced the deprecated `audio.py` / `text_to_speech.py` Speech API
workflow with `realtime/speech.py` and file-based `speech_to_text.py`.
Realtime speech requires a WebSocket workflow, not a model substitution at the
Speech endpoint. `picture.py` now saves image bytes rather than expecting a
DALL-E URL. Azure and Bedrock deployment IDs remain provider-specific.

## Queue Flex requests offline

Run `python examples/flex_queue.py` from the checkout root with this SDK
installed. The async client uses an in-memory transport and a synthetic model.
You need no credentials or network access. The second job runs while the first
waits for capacity. The program prints results in input order.

```text
job=0 state=completed attempts=2
job=1 state=completed attempts=1
```

To adapt `run_flex`, pass one client, one Flex model and a list of text inputs
that you can safely send again. Keep each billing profile in a separate queue.
Leave out tools and other actions that could run twice. The queue turns off
SDK retries and retries only known capacity errors. It honors the server's
retry delay and adds jitter. By default, each job gets up to three attempts
and the whole queue gets 60 seconds.

The queue lives only in memory. To keep results if you cancel a run, pass a
fresh empty list as `progress`. After cancellation, check it in input order.
The list keeps settled replies and any confirmed billing pause even if
cancellation interrupts the queue before it starts the next job.
Save completed results and any unfinished jobs before the process exits.

- **Paused** means a billing error told the client to stop. Fix billing before
  you submit the paused jobs again.
- **Deferred** means the job ran out of attempts or the queue stopped. Schedule the job
  later if it still matters.
- **Failed** means you should inspect the error or incomplete response.
- **Unknown** means the server may have processed the request. Check the
  outcome before you try again. Cancelling a send can also leave this unclear.

If you set `on_call_finished`, the queue records each reply before it calls
your callback. Cancellation or the queue deadline can interrupt the callback.
This step uses internal SDK hooks. If you copy the example with a callback,
use the matching SDK release. After each upgrade, run
`python -m pytest tests/test_flex_queue.py` from the checkout root in the
[development environment](../CONTRIBUTING.md#with-uv).

The queue always requests Flex. Get explicit consent before switching to
another tier that could cost more.

## Move deferrable work to discounted background Responses

Run the offline migration example from the checkout root:

```sh
python examples/background_discounted.py --window 2h
python examples/background_discounted.py --window 8h
```

Both commands use a synthetic model and `httpx2.MockTransport`. They make no
network calls and need no credentials. Each prints `queued: pending`, then
`in_progress: pending`, then `completed: terminal success`. The temporary
checkpoint represents a restart between acceptance and completion.

The example requires an explicit window selection. It sends Responses with
`background=True`, `stream=False`, `service_tier="default"` (Standard), and
`background_options={"completion_window": "2h"}` or `"8h"`. It does not change
the Flex queue or automatically move failed Flex jobs to Standard. Chat
Completions callers must move the request to Responses to use these windows.

Before sending a real request, check that the model supports your window and
the project allows Standard processing. Check retention requirements and
available Batch/Background input tokens. Compare the project's prices with
Flex and get approval for the cost, tier and window before passing
`consent=True`. A discount from Standard can still cost more than Flex.
The synthetic run cannot establish project eligibility. The
[background guide](https://developers.openai.com/api/docs/guides/background#use-discounted-completion-windows)
reviewed for this example describes `2h` and `8h` targets after acceptance,
with model token rates 30% and 40% below Standard respectively. These requests
share capacity limits with Batch and count input tokens at submission. Compare
current pricing, completion time and limits with your existing workflow before
choosing. The example neither measures savings nor guarantees a completion time.

Use a private checkpoint path for each logical job and one worker per path.
`submit` creates the marker before sending and saves the response ID immediately
on acceptance. A repeated submission using that path stops locally. Keep the
checkpoint after the process exits; the demo uses a temporary directory only
because all its responses are simulated. The checkpoint contains only response
ID and status, with no credentials or request content.

`resume` checks the saved ID once and rejects a reply for a different ID.
If the checkpoint has a missing, blank or non-text ID, it sends nothing.
Schedule later checks for `queued` or `in_progress`. Only `completed` with
no error or incomplete details counts as success. If those fields conflict
before a terminal result, the checkpoint records `unknown` and keeps the ID.
`failed`, `incomplete`, and `cancelled` end this response without success.
If a later reply contradicts a saved terminal status, `resume` raises
`ValueError` and leaves the checkpoint intact. Reconcile the discrepancy.
Inspect the returned response's error or incomplete details privately. To stop
server work, call `resume(client, checkpoint, cancel=True)` explicitly. Stopping
a local worker does not cancel the server response. After an uncertain cancel,
retrieve the saved ID to learn the current status.

If you set `on_call_finished`, `submit` and `resume` save the ID and status
from each valid reply before calling your callback. If the write fails, the
callback still reports the SDK outcome. Check the file after a cancellation.
This ordering uses internal SDK hooks. Use the matching SDK release and run
`python -m pytest tests/test_background_discounted.py` from the checkout root
after each upgrade.

SDK retries are disabled for submission and resume. If a disconnect, local
cancellation or checkpoint write failure leaves no saved ID, the marker blocks
another submission. Reconcile the original outcome before deciding what to do;
never delete the marker merely to retry. Unsupported configurations surface the
API error without changing the window, tier or model. Local validation rejects
windows other than `2h` and `8h` before sending. The checkpoint provides no
server-side deduplication or exactly-once execution guarantee. Use a durable
transactional job store for production recovery and concurrent workers.

The request sets `store=False`, but background processing still temporarily
stores response data for execution and retrieval. Review the guide's data
controls before migrating sensitive work. This text-only example adds no tools,
webhook receiver, provider fallback or downstream result delivery.

## Tests

Offline check, no API credentials required:

```sh
python test_examples.py -v
```

Live program checks (real subprocesses, real APIs, no mock responses):

```sh
python test_examples.py --live core -v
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
