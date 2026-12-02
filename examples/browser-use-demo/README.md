# Fieldwork: watch an agent book a table

Fieldwork shows a browser agent completing a task with you in control. The agent
fills out a restaurant reservation, asks before submitting it, and checks that
the saved booking matches what you requested. The restaurant and reservation
are fictional, and all browser actions stay on the local sample page.

You can watch the browser, take over to type or click, return control to the
agent, or stop the task. This demonstrates how to combine model-driven browser
actions with human approval and verification of the actual result.

## Try it

Use Python 3.10 or later. From the SDK checkout root:

```sh
python -m pip install -e . playwright==1.65.2
python -m playwright install chromium
cd examples/browser-use-demo
python server.py
```

Open the private link printed in your terminal. Start in **Rehearsal** mode to
try the interface without an API key: it uses scripted choices and makes no
model requests.

For **Live** mode, set `OPENAI_API_KEY` in your shell before starting the server.
The example uses GPT-6.2 Sol. Choose Responses for model-driven tool calls, or
Decisions to let the model choose among actions proposed by the application.
Live mode uses API credits.

If your Linux setup requires an installed Chrome, change
`example_browser_channel()` in `server.py` to return `"chrome"`. Both browser
choices keep sandboxing enabled. Use `python server.py --port 8080` if you need
a specific local port.

## How it works

`booking.py` connects the sample reservation form to the SDK's browser tools.
`runner.py` manages the task, approval and handoff between you and the agent.
`server.py` serves the dashboard and local page. The final check reads the saved
reservation fields and confirmation, so a model saying “done” isn't enough.

The adapter handles this one form and blocks navigation elsewhere. See the
[BrowserDriver guide](../../docs/browser.md) to build your own adapter, or try
[the read-only browser example](../browser/README.md) for a smaller starting point.

If you copied this folder outside the SDK checkout, install `openai>=3.61.0`
in place of the editable SDK (`-e .` or `-e '.[realtime]'`). Keep the other
dependencies shown above and run the same scripts from the copied folder.

## Check it

From this folder, run the local checks without a model key:

```sh
python exercise.py
python exercise_ui.py
```

With `OPENAI_API_KEY` set, test the real model:

```sh
python exercise_live.py
python exercise_live.py --api decisions
```

The live test approves only the fictional reservation and checks the saved
name, party size, time, seating and confirmation. It uses API credits. All code
and page assets needed by this example are in this folder; you can copy it
elsewhere after installing the SDK and Playwright.
