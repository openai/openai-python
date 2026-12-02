# Follow a spoken conversation

This example turns a spoken conversation into readable user and assistant
transcripts. It sends a recording to the Live API as if someone were speaking,
then prints the assistant's reply as it arrives. It demonstrates how to group
small transcript updates into complete speech segments, including interruptions
and short acknowledgments.

There are two ways to try it: replay a short conversation locally to see how
transcript grouping works, or send an audio recording to a real model.

## Start with the local replay

Use Python 3.10 or later. From the SDK checkout root:

```sh
python -m pip install -e '.[realtime]'
cd examples/live
python transcript_grouper.py
```

No API key or microphone is needed. You'll see user and assistant text build up,
followed by notifications when each segment ends. See
[the transcript grouping guide](transcript_grouper.md) for more detail.

## Try a real conversation

Set `OPENAI_API_KEY` in your shell and provide a short WAV recording:

```sh
python audio_transcript.py /absolute/path/to/speech.wav
```

The recording must be mono, 16-bit PCM at 24 kHz. The example uses GPT-Live-1.1
and sends the recording at its original pace, followed by 15 seconds of silence
so the assistant can finish replying. It prints `user:` and `assistant:` text.
This uses API credits. The script reads the recording into memory, so start
with a brief clip.

If you copied this folder outside the SDK checkout, install `openai[realtime]>=3.61.0`
in place of the editable SDK (`-e .` or `-e '.[realtime]'`). Keep the other
dependencies shown above and run the same scripts from the copied folder.

## Check it

From `examples/`, run `python test_examples.py -v` for the offline transcript
check. Run `python test_examples.py --live live -v` to generate a spoken question,
send it through this program, and check the transcripts and answer. The live
check requires access to both Realtime speech generation and Live.
