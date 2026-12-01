# Ask questions about a website

This example shows how a model can explore a website to answer a question.
Ask about a visit to a fictional museum, and the model reads the visitor guide,
follows links to opening hours and accessibility information, and answers with
links to the pages it used.

The browser is read-only: it can read and navigate the three sample pages, but
cannot fill forms, book a visit, or browse other websites. This makes it a small
starting point for building an assistant that answers questions from your own
site. The pages are served locally, so you don't need to host a website.

## Try it

Use Python 3.10 or later. From the SDK checkout root:

```sh
python -m pip install -e . playwright==1.65.2
python -m playwright install chromium
cd examples/browser
python read_only.py 'Can a group of 14 visit on Monday? Which entrance is accessible?'
```

Set `OPENAI_API_KEY` in your shell before running. The example uses GPT-6.2 Sol
and makes paid API requests. The answer should explain that the museum is closed
on Monday, groups of 12 or more need a reservation, and the accessible entrance
is in the East Courtyard.

Try another question, such as “When is quiet hour?” Edit `reader-site.json` to
change the guide and see how the answer changes. See [the driver guide](README_read_only.md)
for how to adapt the browser to your own pages.

If you copied this folder outside the SDK checkout, install `openai>=3.61.0`
in place of the editable SDK (`-e .` or `-e '.[realtime]'`). Keep the other
dependencies shown above and run the same scripts from the copied folder.

## Check it

Run `python exercise_read_only.py` for local checks that use real Chromium and
simulated model replies, without an API key. From `examples/`, run
`python test_examples.py --live browser -v` to check real model answers and the
booking example. These live checks need an API key and use API credits.

If your Linux setup requires an installed Chrome, change
`example_browser_channel()` in `read_only.py` to return `"chrome"`. Browser
sandboxing stays enabled.
