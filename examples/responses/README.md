# Work with model responses

These examples show how to build beyond a single text prompt: receive an answer
as it streams, turn it into a typed Python object, ask the model to call a
function, or reconnect to work that continues in the background.

Start with `structured_outputs.py`. It asks the model to solve a simple equation
and parses the explanation and answer into a Pydantic model. Then try
`streaming.py` to see the same kind of answer arrive incrementally.

## Try it

Use Python 3.10 or later. From the SDK checkout root:

```sh
python -m pip install -e '.[realtime]' rich
cd examples/responses
python structured_outputs.py
python streaming.py
python websocket.py --show-tool-io
```

Set `OPENAI_API_KEY` in your shell first. The examples use GPT-6.2 Sol directly;
there is no model environment variable to configure. Each run uses API credits.

If you copied this folder outside the SDK checkout, install `openai[realtime]>=3.61.0`
in place of the editable SDK (`-e .` or `-e '.[realtime]'`). Keep the other
dependencies shown above and run the same scripts from the copied folder.

## Explore the examples

| Program | What you'll learn |
| --- | --- |
| `structured_outputs.py` | Parse a math solution into typed steps and a final answer |
| `structured_outputs_tools.py` | Receive typed arguments for a database query function |
| `streaming.py` | Read structured output as it arrives |
| `streaming_tools.py` | Watch function arguments arrive in a stream |
| `background.py`, `background_async.py` | Disconnect from a background response and resume reading it |
| `background_streaming.py`, `background_streaming_async.py` | Resume a background response using the parsed stream helpers |
| `websocket.py` | Continue a three-turn conversation that calls local inventory and supplier functions |
| `multi_agent_streaming.py`, `multi_agent_websocket.py` | Delegate two proposal reviews to agents and compare their findings |

The query examples produce arguments for a sample function; they don't connect
to a database. The multi-agent examples require beta access. Background mode
requires response storage and is not compatible with Zero Data Retention.

## Check the results

From `examples/`, run:

```sh
python test_examples.py --live core websocket -v
python test_examples.py --live multi_agent -v
```

`--live` chooses which groups to run against the real API. `core` checks text,
math, structured output and background examples; `websocket` checks conversation
continuation and tool results; `multi_agent` checks delegated output. These tests
need your API key and use API credits. Omit `--live` to run only offline checks.
