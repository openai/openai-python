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
server delays and adds jitter. Each job gets three attempts by default.
The queue has 60 seconds in total.

To keep results after cancellation, pass a fresh empty list as `progress`.
Save it before exiting. The queue runs in memory.

| State | What to do |
| --- | --- |
| `paused` | Fix billing before resubmitting. |
| `deferred` | Reschedule if needed. |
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
