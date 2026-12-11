# Ask questions about a local video

Use the Responses API to ask questions like “What’s on screen when the music starts?” With client-side `video_read`, the file and its path stay on your machine. Your app sends OpenAI the metadata, frames, and audio the model requests. Those requests can cover the entire clip.

For hosted decoding, upload the video with the [Files API](https://developers.openai.com/api/reference/resources/files/methods/create/) and use the file ID with `execution="server"`.

> **Use trusted files only.** This example runs PyAV and FFmpeg in the same process as your API client. A malicious file could execute code. For user uploads, isolate all parsing, including metadata extraction, in a sandbox with CPU and memory limits, no network access, and no API credentials.

## Run the example

You'll need Python 3.10 or later and a project with access to `video_read`. Set `OPENAI_API_KEY` in your environment and run these commands from the root of the Python SDK repository.

### 1. Install the SDK and video dependencies

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install . "av>=16.1" "Pillow>=12.3"
```

### 2. Choose a clip

If you have a trusted `clip.mp4`, skip to step 3. Otherwise, use `ffmpeg` to generate a four-second sample.

```sh
ffmpeg -f lavfi -i "color=red:s=320x240:d=2:r=10" \
  -f lavfi -i "color=blue:s=320x240:d=2:r=10" \
  -f lavfi -i "sine=frequency=440:duration=4" \
  -filter_complex "[0:v][1:v]concat=n=2:v=1:a=0" \
  -c:v libx264 -c:a aac clip.mp4
```

### 3. Ask a question

Replace `your-model-id` with a model that supports `video_read`. To override it for one run, pass `--model`.

```sh
export OPENAI_VIDEO_MODEL="your-model-id"
python -m examples.responses.client_side_video_understanding clip.mp4 \
  "What changes on screen? When? Does the sound change too?"
```

The command prints a safety warning to stderr and the answer to stdout.

**Example output for the sample clip**

> The screen switches from red to blue at 0:02. The same tone plays for all four seconds.

One question can trigger multiple billable requests. The example has no request cap. Press Ctrl+C to stop it.

## Ask a question from Python

Use `ask_video` to handle the tool calls and return the answer as a string. This snippet uses the same file and environment variables.

```python
import os

from openai import OpenAI
from examples.responses.client_side_video_understanding import ask_video

with OpenAI() as client:
    answer = ask_video(
        client,
        "clip.mp4",
        "What's on screen at 0:01 and 0:03?",
        model=os.environ["OPENAI_VIDEO_MODEL"],
    )
    print(answer)
```

`ask_video` is part of this example. To reuse it, copy the `client_side_video_understanding` directory next to your code and import it with `from client_side_video_understanding import ask_video`.

## How client-side reads work

[`ask_video`](__init__.py) sends your question with an `input_video_reference`. It sets `execution="client"` on both the reference and the `video_read` tool. The model refers to the file by `video_id="clip"`. The helper rejects any other video ID.

The model can make two kinds of calls.

- `video_metadata_call` asks for the duration, display dimensions, source frame rate, and whether the clip has audio.
- `video_read_call` asks the [media reader](media.py) for timestamped JPEG frames, mono WAV audio, or both. The interval includes `start_seconds` and excludes `end_seconds`. The reader crops frames before resizing them.

The helper returns each result with the original `call_id`. If a read fails, it returns a diagnostic with `status="completed"` so the model can adjust its request.

The helper uses `store=False` and keeps the conversation in memory. Each follow-up resends earlier tool calls, media, and encrypted reasoning. To reduce data transfer and cost, ask about a specific time range.

## Troubleshooting

- **Missing `ResponseVideoReadCall`** — Activate the virtual environment and reinstall the SDK from this checkout.
- **Model or tool unavailable** — Check your model ID and project access to `video_read`. The CLI prints the HTTP status and request ID for API status errors.
- **Video won't open** — Try an H.264 MP4 with a known duration and frame rate. You can ask visual questions about silent clips.
- **Read exceeds the media limit** — Start a new question about a shorter interval or ask for fewer frames.

| Media | Limit |
| --- | --- |
| Frames per read | 16,384 |
| JPEG before base64 encoding | 50 MiB |
| Audio data URL including its prefix | 50 MiB |
| All media data URLs per request, including previous reads | Less than 512 MiB |

## Run the tests

The default SDK test suite skips this example. Run its tests separately with synthetic media and a mock API client. No API key is required.

```sh
python -m pip install pytest
python -m pytest examples/responses/client_side_video_understanding
```
