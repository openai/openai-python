"""Opt-in end-to-end checks of example programs; run with python test_examples.py --live core -v.

Run from examples/. No pytest fixtures, mocks, or replacement SDK clients are used.
Each program runs in a copy of its own folder with an independently installed SDK.
"""

from __future__ import annotations

import os
import re
import sys
import json
import wave
import shutil
import signal
import argparse
import tempfile
import unittest
import subprocess
from pathlib import Path
from contextlib import suppress

HERE = Path(__file__).resolve().parent
LIVE_GROUPS: set[str] = set()
DESKTOP_RUNTIME: Path | None = None


class ExampleTests(unittest.TestCase):
    def run_example(self, name: str, *args: str, stdin: str = "", timeout: int = 180) -> tuple[str, Path]:
        source = HERE / name
        temporary = tempfile.TemporaryDirectory(prefix="openai-example-")
        self.addCleanup(temporary.cleanup)
        directory = Path(temporary.name) / "example"
        shutil.copytree(source.parent, directory, ignore=shutil.ignore_patterns("__pycache__", ".*", "*.lock"))
        env = dict(os.environ, NO_COLOR="1", COLUMNS="240", OPENAI_LOG="error")
        # Use the installed SDK, never accidentally import a sibling example folder.
        env.pop("PYTHONPATH", None)
        command = [sys.executable, str(directory / source.name), *args]
        with subprocess.Popen(
            command,
            cwd=directory,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=os.name == "posix",
        ) as process:
            try:
                stdout, _stderr = process.communicate(stdin, timeout=timeout)
            except BaseException:
                if os.name == "posix":
                    with suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
                process.communicate()
                raise
        # Do not expose SDK tracebacks, headers, credentials or response bodies on failure.
        self.assertEqual(process.returncode, 0, f"{name} exited {process.returncode}; output withheld")
        return stdout, directory

    def live(self, group: str = "core") -> None:
        if group not in LIVE_GROUPS:
            self.skipTest(f"Pass --live {group} to run this group")
        self.assertTrue(os.environ.get("OPENAI_API_KEY"), "OPENAI_API_KEY is required for requested live tests")

    def test_offline_transcript(self) -> None:
        text, _ = self.run_example("live/transcript_grouper.py")
        self.assertIn("Tell me more", text)
        self.assertIn("Here is the answer.", text)
        self.assertIn("closed:", text)

    def test_offline_embedding_queue(self) -> None:
        text, _ = self.run_example("embedding_queue.py")
        self.assertEqual(text.strip(), "Completed 2 jobs in 3 sends")

    def test_response_recovery(self) -> None:
        self.live("recovery")
        self.assertTrue(os.environ.get("OPENAI_MODEL"), "Set OPENAI_MODEL to a model that supports encrypted reasoning")
        for name, expected in (
            ("stateless_responses.py", "Second turn completed."),
            ("stream_outcomes.py", "completed"),
        ):
            with self.subTest(program=name):
                text, _ = self.run_example(name)
                self.assertEqual(text.strip(), expected)

    def test_text_programs(self) -> None:
        self.live()
        for name, expected in (
            ("demo.py", r"(?i)this is a test"),
            ("async_demo.py", r"(?i)this is a test"),
            ("httpx2_client.py", r"(?i)this is a test"),
            ("module_client.py", r"(?:os\.listdir|os\.walk|Path|glob|scandir)"),
            ("responses_input_tokens.py", r"input tokens: [1-9][0-9]*"),
        ):
            with self.subTest(program=name):
                text, _ = self.run_example(name)
                self.assertTrue(re.search(expected, text), f"{name}: expected output missing")

    def test_offline_discounted_background(self) -> None:
        for window in ("2h", "8h"):
            with self.subTest(window=window):
                text, _ = self.run_example("background_discounted.py", "--window", window)
                self.assertIn("queued: pending", text)
                self.assertIn("in_progress: pending", text)
                self.assertIn("completed: terminal success", text)

    def test_offline_flex_queue(self) -> None:
        text, _ = self.run_example("flex_queue.py")
        self.assertIn("job=0 state=completed attempts=2", text)
        self.assertIn("job=1 state=completed attempts=1", text)

    def test_math_programs(self) -> None:
        self.live()
        for name in (
            "parsing.py",
            "parsing_stream.py",
            "responses/structured_outputs.py",
            "responses/streaming.py",
            "responses/background.py",
            "responses/background_async.py",
            "responses/background_streaming.py",
            "responses/background_streaming_async.py",
        ):
            with self.subTest(program=name):
                text, _ = self.run_example(name)
                # Equivalent fractional and decimal answers, including LaTeX fractions.
                self.assertTrue(
                    re.search(r"-\s*(?:3\.625|29\s*/\s*8|\\(?:d?frac)\{29\}\{8\})", text),
                    f"{name}: incorrect or missing solution to 8x + 31 = 2",
                )

    def test_tool_programs(self) -> None:
        self.live()
        for name in ("parsing_tools.py", "responses/structured_outputs_tools.py", "responses/streaming_tools.py"):
            with self.subTest(program=name):
                text, _ = self.run_example(name)
                self.assertIn("orders", text)
                self.assertIn("delivered_at", text)
                self.assertIn("expected_delivery_date", text)

    def test_chat_streaming(self) -> None:
        self.live()
        text, _ = self.run_example("streaming.py")
        decoder = json.JSONDecoder()
        chunks = []
        position = 0
        while position < len(text):
            start = text.find("{", position)
            if start < 0:
                break
            chunk, length = decoder.raw_decode(text[start:])
            chunks.append(chunk)
            position = start + length
        for completion_id in {chunk["id"] for chunk in chunks}:
            content = "".join(
                choice["delta"].get("content") or ""
                for chunk in chunks
                if chunk["id"] == completion_id
                for choice in chunk["choices"]
            )
            self.assertTrue(all(str(n) in content for n in range(1, 6)), "Stream did not count to five")
        self.assertEqual(len({chunk["id"] for chunk in chunks}), 2, "Expected sync and async completions")

    def test_websocket_programs(self) -> None:
        self.live("websocket")
        text, _ = self.run_example("responses_websocket.py")
        self.assertEqual(text.count("completed"), 2)
        self.assertTrue(re.search(r"(?i)hello", text))
        self.assertTrue(re.search(r"(?i)goodbye", text))

    def test_websocket_tools(self) -> None:
        self.live("websocket")
        text, _ = self.run_example("responses/websocket.py", "--show-tool-io")
        for tool in ("get_sku_inventory", "get_supplier_eta", "get_quality_alerts"):
            self.assertIn(f"[tool_call] {tool}", text)
        self.assertEqual(text.count("Assistant:"), 3)
        self.assertEqual(text.count("[tool_output]"), 3)

    def test_multi_agent(self) -> None:
        self.live("multi_agent")
        for name in ("multi_agent_streaming.py", "multi_agent_websocket.py"):
            with self.subTest(program=name):
                text, _ = self.run_example("responses/" + name, timeout=300)
                for expected in ("Coordinator:", "Agent:", "Alpha", "Beta"):
                    self.assertIn(expected, text)

    def test_weather_arguments(self) -> None:
        self.live()
        text, _ = self.run_example("parsing_tools_stream.py")
        self.assertIn("get_weather", text)
        self.assertIn("New York", text)
        self.assertIn("San Francisco", text)

    def test_azure(self) -> None:
        if "azure" not in LIVE_GROUPS:
            self.skipTest("Pass --live azure to run this group")
        for name in ("azure.py", "azure_ad.py"):
            with self.subTest(program=name):
                text, _ = self.run_example(name)
                self.assertIn('"choices"', text)
                self.assertTrue(re.search(r"listdir|scandir|glob|Path", text))

    def test_azure_realtime(self) -> None:
        if "azure_realtime" not in LIVE_GROUPS:
            self.skipTest("Pass --live azure_realtime to run this group")
        text, _ = self.run_example("realtime/azure_realtime.py", stdin="Reply with exactly PINEAPPLE.\nq\n")
        self.assertIn("PINEAPPLE", text)

    def test_bedrock(self) -> None:
        if "bedrock" not in LIVE_GROUPS:
            self.skipTest("Pass --live bedrock to run this group")
        for name in ("bedrock.py", "bedrock_runtime.py"):
            with self.subTest(program=name):
                text, _ = self.run_example(name)
                self.assertTrue(re.search(r"(?i)hello", text))

    def test_upload_verification(self) -> None:
        self.live("uploads")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "synthetic.txt"
            path.write_text("Synthetic example upload.\n" * 100)
            for mode in ("disk", "memory"):
                with self.subTest(mode=mode):
                    text, _ = self.run_example("uploads.py", str(path), mode, "--verify-and-delete")
                    self.assertIn("Verified uploaded metadata", text)
                    self.assertIn("Deleted uploaded file", text)

    def test_mtls(self) -> None:
        self.live("mtls")
        for name in ("mtls_httpx.py", "mtls_httpx_async.py", "mtls_httpx2.py", "mtls_httpx2_async.py"):
            with self.subTest(program=name):
                text, _ = self.run_example(name)
                self.assertIn("data=", text)
                self.assertIn("has_more=", text)

    def test_x509(self) -> None:
        if "x509" not in LIVE_GROUPS:
            self.skipTest("Pass --live x509 to run this group")
        self.assertEqual(os.environ.get("OPENAI_AUTH_MODE"), "x509", "Select real X.509 authentication")
        for name in ("x509_workload_identity.py", "x509_workload_identity_async.py"):
            with self.subTest(program=name):
                text, _ = self.run_example(name)
                self.assertTrue(re.search(r"(?i)hello|hi|help", text))

    def test_realtime_text(self) -> None:
        self.live("realtime")
        text, _ = self.run_example("realtime/realtime.py", stdin="Reply with exactly PINEAPPLE.\nq\n")
        self.assertIn("PINEAPPLE", text)

    def test_speech_roundtrip(self) -> None:
        self.live("audio")
        _, directory = self.run_example("realtime/speech.py")
        path = directory / "speech.wav"
        with wave.open(str(path)) as audio:
            self.assertEqual((audio.getnchannels(), audio.getsampwidth(), audio.getframerate()), (1, 2, 24000))
            self.assertGreater(audio.getnframes(), 2400)
        text, _ = self.run_example("speech_to_text.py", str(path))
        self.assertTrue(all(word in text.lower() for word in ("fox", "dog")), "Speech roundtrip lost the spoken words")

    def test_live_transcripts(self) -> None:
        self.live("live")
        _, directory = self.run_example("realtime/speech.py", "--text", "Hello! What is two plus two?")
        text, _ = self.run_example("live/audio_transcript.py", str(directory / "speech.wav"))
        self.assertIn("user:", text)
        self.assertIn("assistant:", text)
        self.assertTrue(re.search(r"(?i)four|\b4\b", text), "Live assistant did not answer the audio question")

    def test_images(self) -> None:
        self.live("images")
        from PIL import Image

        for name, artifact in (("picture.py", "picture.png"), ("image_stream.py", "final_image.png")):
            with self.subTest(program=name):
                text, directory = self.run_example(name, timeout=300)
                self.assertIn("Saved", text)
                with Image.open(directory / artifact) as image:
                    self.assertEqual(image.size, (1024, 1024))
                    image.verify()

    def test_browser_reader(self) -> None:
        self.live("browser")
        text, _ = self.run_example(
            "browser/read_only.py", "Can a group of 14 visit on Monday? Which entrance is accessible?"
        )
        for fact in ("monday", "closed", "reservation", "east courtyard", "http://reader.invalid/"):
            self.assertIn(fact, text.lower())

    def test_browser_booking(self) -> None:
        self.live("browser")
        text, _ = self.run_example("browser-use-demo/exercise_live.py", timeout=300)
        self.assertIn("PASS live booking", text)

    def test_decisions_booking(self) -> None:
        self.live("decisions")
        text, _ = self.run_example("browser-use-demo/exercise_live.py", "--api", "decisions", timeout=300)
        self.assertIn("PASS live booking", text)

    def test_desktop(self) -> None:
        self.live("desktop")
        runtime = DESKTOP_RUNTIME
        self.assertTrue(runtime, "Pass --runtime-dir with an already provisioned desktop runtime")
        text, _ = self.run_example(
            "computer-desktop/run.py", "--live", "--runtime-dir", str(runtime), stdin="yes\n", timeout=300
        )
        self.assertIn('"verified": true', text)
        self.assertIn('"uncertainEffects": false', text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        nargs="+",
        default=[],
        choices=(
            "core",
            "recovery",
            "websocket",
            "multi_agent",
            "realtime",
            "audio",
            "images",
            "live",
            "browser",
            "decisions",
            "uploads",
            "azure",
            "azure_realtime",
            "bedrock",
            "mtls",
            "x509",
            "desktop",
        ),
        help="Run selected groups against real APIs (uses API credits); omitted groups are skipped",
    )
    parser.add_argument("--runtime-dir", type=Path, help="Provisioned desktop runtime for the desktop group")
    options, unittest_args = parser.parse_known_args()
    LIVE_GROUPS = set(options.live)
    DESKTOP_RUNTIME = options.runtime_dir
    unittest.main(argv=[sys.argv[0], *unittest_args])
