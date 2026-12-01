# Talk to a model in real time

These examples show how to keep a conversation open while text and audio arrive
in a stream. Try a typed conversation, generate a spoken WAV file, or use the
push-to-talk app to speak through your microphone and hear the reply.

## Try it

Use Python 3.10+ and install `openai[realtime]>=3.36.1`. For checkout development,
install `python -m pip install -e '.[realtime]'` from the SDK root first.
Change into this folder and export `OPENAI_API_KEY`. Requests use API credits.

```sh
python realtime.py
python speech.py --text 'The quick brown fox jumps over the lazy dog.' --output speech.wav
```

`realtime.py` accepts text in the terminal and streams a text reply; type `q`
to quit. It defaults to `gpt-realtime-2.1`. `speech.py` defaults to
`gpt-realtime-2.1-mini` and writes **AI-generated** audio as mono, 16-bit,
24 kHz PCM WAV, with a 90-second deadline. Neither needs a microphone or speaker.
Both models are specified directly in the scripts.

For the microphone/speaker TUI, also install `textual`, `numpy`, and
`sounddevice`, and install the PortAudio runtime using your OS package manager.
Then run `python push_to_talk_app.py`: K starts/stops capture and Q quits.
`audio_util.py` is its local PCM playback helper. Try speaking, pausing and interrupting a reply to explore the interaction.
You need working input/output devices for this app.

`azure_realtime.py` uses Azure Entra identity. Install `azure-identity`, configure
your Azure credentials, and set `AZURE_OPENAI_ENDPOINT` and
`AZURE_OPENAI_DEPLOYMENT_NAME` to a provisioned Realtime deployment. It uses the
same terminal conversation as `realtime.py`; the deployment is resource-specific.

From `examples/`, run `python test_examples.py --live realtime audio -v`.
These tests feed terminal input, validate generated WAV frames, and transcribe
the saved speech to check its words. Hardware playback is a separate manual check.
The old Speech API examples were removed; Realtime models cannot be passed to
`audio.speech.create`.
