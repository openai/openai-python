# Structured Outputs Parsing Helpers

The OpenAI API supports extracting JSON from the model with the `response_format` request param, for more details on the API, see [this guide](https://platform.openai.com/docs/guides/structured-outputs).

The SDK provides a `client.chat.completions.parse()` method which is a wrapper over the `client.chat.completions.create()` that
provides richer integrations with Python specific types & returns a `ParsedChatCompletion` object, which is a subclass of the standard `ChatCompletion` class.

## Auto-parsing response content with Pydantic models

You can pass a pydantic model to the `.parse()` method and the SDK will automatically convert the model
into a JSON schema, send it to the API and parse the response content back into the given model.

```py
from typing import List
from pydantic import BaseModel
from openai import OpenAI


class Step(BaseModel):
    explanation: str
    output: str


class MathResponse(BaseModel):
    steps: List[Step]
    final_answer: str


client = OpenAI()
completion = client.chat.completions.parse(
    model="gpt-6.2-sol",
    messages=[
        {"role": "system", "content": "You are a helpful math tutor."},
        {"role": "user", "content": "solve 8x + 31 = 2"},
    ],
    response_format=MathResponse,
)

message = completion.choices[0].message
if message.parsed:
    print(message.parsed.steps)
    print("answer: ", message.parsed.final_answer)
else:
    print(message.refusal)
```

## Parsing Responses API output

Use `client.responses.parse(..., text_format=YourModel)` to parse Responses API
output into a Pydantic model. The same parsing rules apply to
`client.responses.stream(..., text_format=YourModel)` and their async equivalents.

- Messages with `phase="final_answer"` are parsed. Messages with no phase or a
  null phase retain the legacy behavior and are also parsed.
- Commentary and other explicit phases keep their original text and metadata,
  with `parsed=None`, even when the text happens to match the schema.
- `output_parsed` returns the first parsed result, or `None` when there is none.
  A refusal does not cause commentary to be used as a fallback answer.
- Invalid JSON or schema-invalid text in an eligible message still raises a
  validation error. Missing phases are not inferred from the text or model name.

`output_text` continues to concatenate all output text, including commentary.
Use `output_parsed` for the structured result and retain `output` when replaying
messages so their phases are preserved.

Editing text or a refusal in a `response.output_item.done` preview does not
redact the final answer. The stream helper can recover the original words even
when the last event omits its output. Before displaying, logging, or saving a
final or partial result, include only fields you've checked and redacted.
Parsed values, citation filenames, and token details can also contain the text.

When the output schema changes during a conversation, pass `parse_as` to
`client.responses.parse()` to select the local output type. For example, if a
previous turn switched to `DetailedAnswer`, continue with this call.

```py
response = client.responses.parse(
    model=model,
    previous_response_id=previous.id,
    input="Explain the evidence.",
    parse_as=DetailedAnswer,
)
```

The SDK parses the answer as `DetailedAnswer`. The request inherits its output
format from the previous turn. If you also pass `text_format=ShortAnswer`,
the request sends that class's schema as the top-level format. Pass
`parse_as=None` to read unparsed text when the previous turn reset the format.
You can also pass a format update directly in `input`. For example, given a
JSON schema format named `detailed_format`:

```py
response = client.responses.parse(
    model=model,
    input=[
        {"type": "configuration_update", "text": {"format": detailed_format}},
        {"role": "user", "content": "Explain the evidence."},
    ],
    parse_as=DetailedAnswer,
)
```

To switch back to plain text, send `{"type": "text"}` as the update's format.
A reasoning-only update keeps the active format. Retrieved configuration items
include `item.text.format` when the input supplied it.

## Auto-parsing function tool calls

The `.parse()` method will also automatically parse `function` tool calls if:

- You use the `openai.pydantic_function_tool()` helper method
- You mark your tool schema with `"strict": True`

For example:

```py
from enum import Enum
from typing import List, Union
from pydantic import BaseModel
import openai


class Table(str, Enum):
    orders = "orders"
    customers = "customers"
    products = "products"


class Column(str, Enum):
    id = "id"
    status = "status"
    expected_delivery_date = "expected_delivery_date"
    delivered_at = "delivered_at"
    shipped_at = "shipped_at"
    ordered_at = "ordered_at"
    canceled_at = "canceled_at"


class Operator(str, Enum):
    eq = "="
    gt = ">"
    lt = "<"
    le = "<="
    ge = ">="
    ne = "!="


class OrderBy(str, Enum):
    asc = "asc"
    desc = "desc"


class DynamicValue(BaseModel):
    column_name: str


class Condition(BaseModel):
    column: str
    operator: Operator
    value: Union[str, int, DynamicValue]


class Query(BaseModel):
    table_name: Table
    columns: List[Column]
    conditions: List[Condition]
    order_by: OrderBy


client = openai.OpenAI()
completion = client.chat.completions.parse(
    model="gpt-6-luna",
    reasoning_effort="none",
    messages=[
        {
            "role": "system",
            "content": "You are a helpful assistant. The current date is August 6, 2024. You help users query for the data they are looking for by calling the query function.",
        },
        {
            "role": "user",
            "content": "look up all my orders in may of last year that were fulfilled but not delivered on time",
        },
    ],
    tools=[
        openai.pydantic_function_tool(Query),
    ],
    tool_choice="required",
)

tool_call = (completion.choices[0].message.tool_calls or [])[0]
print(tool_call.function)
assert isinstance(tool_call.function.parsed_arguments, Query)
print(tool_call.function.parsed_arguments.table_name)
```

### Differences from `.create()`

The `chat.completions.parse()` method imposes some additional restrictions on it's usage that `chat.completions.create()` does not.

- If the completion completes with `finish_reason` set to `length` or `content_filter`, the `LengthFinishReasonError` / `ContentFilterFinishReasonError` errors will be raised.
- Only strict function tools can be passed, e.g. `{'type': 'function', 'function': {..., 'strict': True}}`

# Streaming Helpers

For the Responses API, see the [streaming example](examples/responses/streaming.py).
For Chat Completions, see the [streaming helper](#chat-completions-api) below.

## Chat Completions API

The SDK provides a `.chat.completions.stream()` method that wraps the `.chat.completions.create(stream=True)` stream providing a more granular event API & automatic accumulation of each delta.

It also supports all aforementioned [parsing helpers](#structured-outputs-parsing-helpers).

Unlike `.create(stream=True)`, the `.stream()` method requires usage within a context manager to prevent accidental leakage of the response:

```py
from openai import AsyncOpenAI

client = AsyncOpenAI()

async with client.chat.completions.stream(
    model="gpt-6.2-sol",
    messages=[...],
) as stream:
    async for event in stream:
        if event.type == "content.delta":
            print(event.delta, flush=True, end="")
```

When the context manager is entered, a `ChatCompletionStream` / `AsyncChatCompletionStream` instance is returned which, like `.create(stream=True)` is an iterator in the sync client and an async iterator in the async client. The full list of events that are yielded by the iterator are outlined [below](#chat-completions-events).

When the context manager exits, the response will be closed, however the `stream` instance is still available outside
the context manager.

### Chat Completions Events

These events allow you to track the progress of the chat completion generation, access partial results, and handle different aspects of the stream separately.

Below is a list of the different event types you may encounter:

#### ChunkEvent

Emitted for every chunk received from the API.

- `type`: `"chunk"`
- `chunk`: The raw `ChatCompletionChunk` object received from the API
- `snapshot`: The current accumulated state of the chat completion

#### ContentDeltaEvent

Emitted for every chunk containing new content.

- `type`: `"content.delta"`
- `delta`: The new content string received in this chunk
- `snapshot`: The accumulated content so far
- `parsed`: The partially parsed content (if applicable)

#### ContentDoneEvent

Emitted when the content generation is complete. May be fired multiple times if there are multiple choices.

- `type`: `"content.done"`
- `content`: The full generated content
- `parsed`: The fully parsed content (if applicable)

#### RefusalDeltaEvent

Emitted when a chunk contains part of a content refusal.

- `type`: `"refusal.delta"`
- `delta`: The new refusal content string received in this chunk
- `snapshot`: The accumulated refusal content string so far

#### RefusalDoneEvent

Emitted when the refusal content is complete.

- `type`: `"refusal.done"`
- `refusal`: The full refusal content

#### FunctionToolCallArgumentsDeltaEvent

Emitted when a chunk contains part of a function tool call's arguments.

- `type`: `"tool_calls.function.arguments.delta"`
- `name`: The name of the function being called
- `index`: The index of the tool call
- `arguments`: The accumulated raw JSON string of arguments
- `parsed_arguments`: The partially parsed arguments object
- `arguments_delta`: The new JSON string fragment received in this chunk

#### FunctionToolCallArgumentsDoneEvent

Emitted when a function tool call's arguments are complete.

- `type`: `"tool_calls.function.arguments.done"`
- `name`: The name of the function being called
- `index`: The index of the tool call
- `arguments`: The full raw JSON string of arguments
- `parsed_arguments`: The fully parsed arguments object. If you used `openai.pydantic_function_tool()` this will be an instance of the given model.

#### LogprobsContentDeltaEvent

Emitted when a chunk contains new content [log probabilities](https://cookbook.openai.com/examples/using_logprobs).

- `type`: `"logprobs.content.delta"`
- `content`: A list of the new log probabilities received in this chunk
- `snapshot`: A list of the accumulated log probabilities so far

#### LogprobsContentDoneEvent

Emitted when all content [log probabilities](https://cookbook.openai.com/examples/using_logprobs) have been received.

- `type`: `"logprobs.content.done"`
- `content`: The full list of token log probabilities for the content

#### LogprobsRefusalDeltaEvent

Emitted when a chunk contains new refusal [log probabilities](https://cookbook.openai.com/examples/using_logprobs).

- `type`: `"logprobs.refusal.delta"`
- `refusal`: A list of the new log probabilities received in this chunk
- `snapshot`: A list of the accumulated log probabilities so far

#### LogprobsRefusalDoneEvent

Emitted when all refusal [log probabilities](https://cookbook.openai.com/examples/using_logprobs) have been received.

- `type`: `"logprobs.refusal.done"`
- `refusal`: The full list of token log probabilities for the refusal

### Chat Completions stream methods

A handful of helper methods are provided on the stream class for additional convenience,

**`.get_final_completion()`**

Returns the accumulated `ParsedChatCompletion` object

```py
async with client.chat.completions.stream(...) as stream:
    ...

completion = await stream.get_final_completion()
print(completion.choices[0].message)
```

**`.until_done()`**

If you want to wait for the stream to complete, you can use the `.until_done()` method.

```py
async with client.chat.completions.stream(...) as stream:
    await stream.until_done()
    # stream is now finished
```

## Assistant Streaming API

The Assistants API shut down on August 26, 2026. Follow the
[Assistants migration guide](https://developers.openai.com/api/docs/assistants/migration)
to move from threads and runs to Responses and Conversations.
The [streaming example](examples/responses/streaming.py) shows how to handle
errors and incomplete responses before using the final result.

# Polling Helpers

Adding files to a vector store is asynchronous. The following methods poll
until processing reaches a terminal state. Check the returned status and,
for batches, the failed file count before using the vector store.

- `client.vector_stores.files.upload_and_poll()`
- `client.vector_stores.files.create_and_poll()`
- `client.vector_stores.file_batches.create_and_poll()`
- `client.vector_stores.file_batches.upload_and_poll()`

Use `poll_interval_ms` to set the interval between checks.

# Beta Agents session access programs

Use `session_cyber_access_program` to read the explicit selection. It returns
`None` when the session uses the model default. The original response dictionary
remains available when the server sends `access_programs`.

```python
from openai.lib.beta.agents import session_cyber_access_program

session = client.beta.agents.sessions.retrieve(SESSION_ID)
program = session_cyber_access_program(session)
```

Pass `access_programs={"cyber": "standard"}` to `sessions.create()` or
`sessions.update()` to select a program. On update, omit `access_programs` to keep
the current selection. Pass `None` or `{"cyber": None}` to restore the model default.

# Beta Agents turn results

Both streamed session creation and the one-turn session helper can collect the final
answer. Call `get_final_result()` directly, or enable `with_result_collection()`
before iterating to display progress. Registered tool handlers run while either stream drains.

```python
with client.beta.agents.sessions.create(
    agent={"model": MODEL},
    environment={"type": "none"},
    input="Explain this policy.",
    stream=True,
) as stream:
    result = stream.get_final_result()

print(result.output_text)

with client.beta.agents.sessions.stream(
    result.session_id,
    input="Give me an example.",
    tool_handlers=handlers,
).with_result_collection() as stream:
    for event in stream:
        show_progress(event)
    followup = stream.get_final_result()

print(followup.output_text)
```

With `AsyncOpenAI`, await creation, use `async with` / `async for`, and await
`get_final_result()`. The result exposes `output_text`, `turn`, final `messages`,
`session_id`, and `turn_id`. Collection raises `AgentTurnResultError` when a complete
successful answer cannot be established.

## Deferred typed Responses tools

Use `openai.pydantic_responses_function_tool()` for a flat Responses definition
that retains Pydantic argument parsing in both `responses.parse()` and
`responses.stream()`. Enable deferred loading alongside hosted tool search:

```python
tool = openai.pydantic_responses_function_tool(LookupItem, defer_loading=True)
response = client.responses.parse(
    model=MODEL,
    input="Find catalog item A123.",
    tools=[{"type": "tool_search"}, tool],
)
for item in response.output:
    if item.type == "function_call":
        arguments = item.parsed_arguments  # LookupItem
```

The existing `pydantic_function_tool()` remains available for Chat Completions
and its Responses compatibility path. The API validates tool-search configuration.

## Typed beta Agents tools

Bind an annotated function or bound method once, then reuse its definition and local handler:

```py
from openai.lib.beta.agents import function_tool


@function_tool(name="lookup_item", description="Look up a catalog item.")
def lookup(item_id: str) -> dict[str, str]:
    return {"item_id": item_id, "name": "Notebook"}


with client.beta.agents.sessions.create(
    agent={"model": MODEL, "tools": [lookup.definition]},
    environment={"type": "none"},
    input="Find catalog item A123.",
    stream=True,
    tool_handlers={lookup.name: lookup},
) as stream:
    print(stream.get_final_result().output_text)
```

For an existing Pydantic argument model, use an explicit binding:

```py
from pydantic import BaseModel
from openai.lib.beta.agents import pydantic_function_tool


class LookupArguments(BaseModel):
    item_id: str


lookup = pydantic_function_tool(
    LookupArguments,
    name="lookup_item",
    handler=catalog.lookup,
)
# catalog.lookup receives a validated LookupArguments instance.
```

Callbacks run after their call event is yielded. They can be async with `AsyncOpenAI`.
The same `tool_handlers` mapping works with `sessions.stream()` for follow-up turns;
creation requires `stream=True`. Existing dictionary handlers still work.

For hosted tool search, set `defer_loading=True` on the Agents decorator,
`pydantic_function_tool()`, or `FunctionTool` constructor. Register the same
handler as usual:

```python
@function_tool(defer_loading=True)
def lookup_item(item_id: str) -> str:
    """Look up a catalog item."""
    return catalog.lookup(item_id)


tools = [{"type": "tool_search"}, lookup_item.definition]
handlers = {lookup_item.name: lookup_item}
```

### Observing local tool failures

Use `on_tool_error` to log or monitor failures in argument validation, handler
execution, or output serialization. The callback receives an `AgentToolError`
from `openai.lib.beta.agents`; its original exception stays local. The model
still receives the generic tool failure, and the SDK does not log automatically.
Exception messages and tracebacks may contain sensitive data; apply your
application’s redaction policy before logging them.

```python
def report_tool_error(failure):
    logger.error(
        "Tool %s failed during %s (call %s)",
        failure.tool_name,
        failure.stage,
        failure.call_id,
    )


with client.beta.agents.sessions.stream(
    SESSION_ID,
    input="Find catalog item A123.",
    tool_handlers=handlers,
    on_tool_error=report_tool_error,
) as stream:
    stream.until_done()
```

`AsyncOpenAI` also accepts an async observer. Ordinary observer exceptions are
ignored so the original tool failure can still be submitted; cancellation is
not suppressed. Submission errors propagate normally without invoking this callback.

### Typed Agents output (beta)

Pass a Pydantic model (or a Pydantic v2 dataclass) to generate the Agents output
schema and parse the completed answer. Schemas use the same normalization as
Responses; the API validates which schema features it supports.

```python
from pydantic import BaseModel


class Report(BaseModel):
    summary: str
    findings: list[str]


with client.beta.agents.sessions.create(
    agent={"model": MODEL},
    environment={"type": "none"},
    input="Summarize the findings.",
    stream=True,
    output_type=Report,
) as stream:
    result = stream.get_final_result()
print(result.output_parsed)
```

For a session already configured with that schema, use
`sessions.stream(session_id, input="Update the report.", output_type=Report)`.
This only selects the local parser; it does not change the session's schema.
`output_parsed` exposes the first parsed final text part; every final text part is validated.
`result.parse(Report)` parses an existing raw result. `AgentOutputParseError.result`
retains the completed raw answer if validation fails. With `AsyncOpenAI`, await
creation and the result getter, and use `async with`.

### Stage files and download a turn artifact

```python
from pathlib import Path

prepared = client.beta.agents.environments.files.prepare(
    {
        "/workspace/source.pdf": Path("source.pdf"),
    }
)
session = client.beta.agents.sessions.create(
    agent={"model": MODEL},
    environment={"type": "openai_hosted", "files": prepared.files},
)
with client.beta.agents.sessions.stream(
    session.id, input="Read source.pdf and write /workspace/outputs/report.md."
) as stream:
    result = stream.get_final_result()

artifacts = client.beta.agents.sessions.artifacts.for_result(result)

# Read in memory, or stream to an application-owned local path.
report_bytes = artifacts.content("/workspace/outputs/report.md").content
artifact = artifacts.download("/workspace/outputs/report.md", to=Path("downloaded-report.md"))
```

Use `prepare_directory("docs", destination="/workspace/docs", include=["**/*.md"])`
for a selected directory snapshot, or `files.upload(environment_id, file=Path(...),
path="/workspace/source.pdf")` to stage a file in an existing environment.
Directory selection follows `Path.glob` semantics, including skipping unreadable directories.
Uploads remain caller-owned: use `prepared.uploaded_file_ids` with the ordinary
Files API when ready to delete them. Preparation errors expose partial uploads
through `error.prepared`. A batch of multiple uploads cannot share one explicit
`Idempotency-Key`.

Local path/directory uploads are intended for static application-owned files and
stable directories. They do not sandbox untrusted path selection or hostile local
filesystem writers. With `AsyncOpenAI`, await preparation, staging, and artifact downloads.
