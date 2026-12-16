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

## Check job inputs offline

Run `python examples/check_job_inputs.py` from the checkout root. The synthetic
example prints advisory JSON diagnostics without credentials or network access.
Copy `check_job_inputs.py` together with `job_input_rules.json` to reuse it.

Call `check_settings(model, settings)`, `check_image_url(value)`,
`check_image_content(content)`, or `lint_schema(schema)` before starting a job.
Each returns a list of records with `code`, `path`, `allowed`, `source`, and
`metadata_version`.
An empty list means these limited checks found no issue. It does not prove that
the API will accept the request or that the selected model is available.
The checks leave your inputs and chosen model unchanged.

Pass `reasoning_effort` for Chat Completions or `reasoning.effort` for Responses.
The demo flags `temperature` with high effort. For that model, omit `temperature`
or set `reasoning_effort` to `"none"` in Chat Completions. If you supply both
`reasoning_effort` and `reasoning`, the check warns instead of choosing one.

The Python and Node examples share a [snapshot of the rules](job_input_rules.json)
so workers can check the same settings offline. Version 4 covers five exact
model IDs. Only rules marked `chat_effort` cover Chat Completions.
If you get `unknown_model_settings`, the example has no rule for that model
and API. The API may still accept the request. For `unsupported_effort`,
compare the values in `allowed` with the linked guide before changing your
request. The example ignores unknown fields.

If you omit the effort setting, include `messages` for Chat Completions or
`input` for Responses. Null values do not identify the API. The check warns if
you mix fields from both APIs. It skips API-specific advice when it cannot
identify the API.

If you get `omit_null_field`, remove the key at `path`. Some Chat Completions
configurations reject a null `reasoning_effort`. Omit the key to use the
default. In Responses, remove top-level `logprobs` even when its value is null.
A `reasoning` object identifies Responses even without `input`. Check that the
full request includes all required fields before sending it.

Both APIs allow null `temperature`, `top_p` and `top_logprobs`.

If you get `invalid_type`, check the field at `path`. Use finite JSON numbers
for `temperature` and `top_p`, an integer for `top_logprobs` and a boolean for
Chat Completions `logprobs`.

If you get `out_of_range`, check `path` first. For `/top_logprobs`, use the
count limits for your API below. The numeric ranges are 0 to 2 for
`temperature` and 0 to 1 for `top_p`. Your model can restrict them further.

If the model rule omits effort `"none"`, the example suggests removing an
invalid `temperature` or `top_p`. Even a number in range can fail. For example,
changing `temperature` from `"0.5"` to `0.5` can still fail if the model only
accepts its default. Omit the field if the default suits your job. Check
the other settings again before submitting the request.

In Chat Completions, `out_of_range` at `/presence_penalty` means the number is
below -2 or above 2. Omit `presence_penalty` if you are unsure whether your
model supports it.

Some Chat models reject `top_p` values that equal zero after truncation to 16
decimal places. Omit `top_p` to use the default. If the rule lists effort
`"none"`, you can also use `top_p=0.5` with that effort.

In Python, pass `top_logprobs=1`. Python sends `1.0` as a decimal, which the API
rejects for an integer field.

Chat Completions requires `logprobs=True` when you set `top_logprobs`, even to
zero. The flag alone does not make the model support log probabilities.
If the rule does not list `"none"`, the check warns even if you omit effort.
Omit both fields only if your job can run without log probabilities.
Otherwise, choose a model that supports them. Use `reasoning_effort="none"`
only if the model supports it and changing effort suits your job.

[Responses](https://developers.openai.com/api/reference/resources/responses/methods/create)
accepts integers from 0 to 20 for `top_logprobs` when the model supports log
probabilities.
[Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)
documents the same range. The Chat example checks for a nonnegative
value that fits in a signed 64-bit integer. The model can set a lower limit. To get
just the sampled token's log probability, set `logprobs=True` and omit
`top_logprobs` or set it to `0`.

The check allows `temperature=1` on both APIs. It also allows Chat Completions
`top_p=1` and `logprobs=False` without a count.

In Responses, a `top_p` value that truncates to zero uses the model default.
The default varies by model. An explicit value such as `top_p=1` can trigger a
warning even if it matches your model's default. Omit `top_p` to use the
default.

Responses does not accept a top-level `logprobs` field. If the model restricts
log probabilities at your chosen effort, omit `top_logprobs` or set it to `0`.
Also remove every `message.output_text.logprobs` entry from `include`. Keep the
other entries.

For the Responses models in this example, log probabilities require
`reasoning.effort="none"`. If the model does not support `"none"`, remove the
log probability settings even when you omit effort. Changing `"2"` to `2` alone
still triggers the warning at high effort.

Drop these fields only if your job can run without log probabilities.
Otherwise, use a model and effort that support them.

The check uses a default effort only if the rule lists one. Model defaults
and account settings can differ from these rules, so you may see a warning
for a request the API accepts. When migrating a reasoning request, start
without `temperature` or `top_p`. Add each setting only after you confirm
the model and effort support it.

When reasoning prevents log probabilities, the check skips `include` arrays
longer than 16,384 items and returns `include_budget`. Review those arrays
separately.

For Responses requests, call `check_responses_request(body)` separately from
model settings checks. A non-null top-level `prompt` field produces the fixed
`saved_prompts_deprecated` advisory at `/prompt`, even for an unknown model.
Omitted and null fields pass. Empty objects, empty strings, false and zero still
warn. The check does not inspect nested prompt fields or print submitted values.
Use the [prompt migration guide](https://developers.openai.com/api/docs/guides/prompting/migrate-from-prompt-object) to recover the prompt's instructions and settings in application code.
For example, check an explicitly corrected request without sending it:

```python
from examples.check_job_inputs import check_responses_request

body = {
    "model": "your-model-id",
    "instructions": "Answer briefly.",
    "input": "Summarize this text.",
    "temperature": 0,
}
assert check_responses_request(body) == []
```

Choose the model and copy the original instructions, variables and settings
explicitly. The helper neither rewrites nor rejects requests and does not apply
the Responses rule to Chat Completions or other endpoints.

Image checks inspect syntax only. Use lowercase prefixes to match the API.
The `image_url_prefix` warning flags other casing separately from malformed
syntax. The checks do not fetch or decode images, inspect the media type,
measure the image size, or prove reachability.

Pass one message's `content` list to `check_image_content`. The demo reports
`/content/1/image_url/url` for the second Chat Completions part. A Responses
image URL at the same position uses `/content/1/image_url`. The check skips
Responses images that use only a file ID. It never prints the URL.

In a Responses `input_image` part, supply exactly one non-null source, either
`image_url` or `file_id`. With both or neither, `image_source_count` points to
the part, such as `/content/1`. If both are present and the URL is malformed,
you get the specific URL warning instead. Keep a valid file ID and remove the
URL, or fix the URL and remove the file ID. The check cannot validate a file ID or verify access.

The check examines up to 3,000 positions per call, enough for 1,500 images with
one text part each. Text and empty slots count toward this limit. You can get
one warning per position. If more parts remain, you also get
`image_content_budget` at `/content`. Check the remaining parts separately.
Positions start at zero for each call.

`lint_schema` checks the root object, nested and nullable objects, required
names, array items and root definitions. For a strict object, include
`properties`, list each property once in `required` and set
`additionalProperties` to `false`. A schema in `additionalProperties` triggers
`schema_additional_properties` even if that schema is valid on its own.
The check also reports issues inside that schema. It does not expand
references or validate the full JSON Schema grammar.

If both root maps exist, the check uses `$defs`, even when a property refers
to `#/definitions/item`. Keep one map and use matching references such as
`#/$defs/item`. The `schema_missing_definition` warning means the active
map lacks that name. This check covers simple names of up to 256 letters
(ASCII), digits, dots, underscores or hyphens. It skips `anyOf` branches
and incomplete maps.

For example, `schema_items` at `/schema/properties/@0/items` means the first
property is an array without an item schema. If you supply an empty item
schema, `schema_missing_type` points to `/schema/properties/@0/items/type`.
For a list of strings, use `{"type": "array", "items": {"type": "string"}}`.

`schema_all_of` flags `allOf`. `schema_composition` flags `oneOf` or `not`.
For example, replace `{"allOf":[{"type":"string"}]}` with
`{"type":"string"}`. Preserve every constraint. Switching to `anyOf` can
allow values you intended to exclude.

`schema_literal` flags an object or array used as a constant or the only
enum value. Describe the structure with a schema. For a fixed string,
include its type, as in `{"type":"string","const":"ready"}`.

The check warns about `allOf` in direct branches of a plain `anyOf`. It
skips ambiguous combinations inside typed, literal or nested unions. A
missing warning does not mean the service accepts the schema.

If you get `schema_ref_siblings`, use the local `$ref` on its own or replace
it with the full schema. The check skips this warning under `anyOf`. It does
not check every combination of keywords or infer types for unfamiliar syntax.

Pass plain JSON data to the check. It schedules up to 1,000 entries,
including the root. If you get `schema_lint_budget`, review the rest separately.
Paths use positions such as `/schema/properties/@0` to avoid disclosing
submitted names. Count from zero in the local dictionary's insertion order.
JavaScript can list numeric keys in a different order. Diagnostics include
fixed guidance and documentation links. They omit submitted values.

### Refresh the rules

The snapshot does not refresh automatically or determine model access.
Review each linked guide for supported settings, defaults, and restrictions.
Set `chat_effort` only when the guide confirms the rules for Chat Completions.
Update the rules, increment `version`, and record the source revision in the
change. Keep private identifiers and request data out of the rules.

Keep `examples/job_input_rules.json` identical to the Node example's
`examples/client/job_input_rules.json`. Update `tests/fixtures/job-inputs.json`
in both repositories with the same cases. Run
`python -m unittest tests.test_check_job_inputs` and the offline example.
Check the Node fixtures and demo too. Keep rule updates separate from changes
to application defaults.
