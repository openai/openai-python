"""Exercise job approval with real SDK parsing and no network access."""

import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import httpx2

from openai import OpenAI, APITimeoutError, PermissionDeniedError
from examples.check_job_access import run_job


def message(text: str, phase: str | None = None) -> dict[str, object]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "phase": phase,
        "content": [{"type": "output_text", "text": text, "annotations": []}],
    }


def reply(**changes: object) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "resp_test",
            "object": "response",
            "created_at": 0,
            "model": "chosen",
            "status": "completed",
            "output": [message("positive")],
            "usage": {"input_tokens": 10, "output_tokens": 1, "total_tokens": 11},
            **changes,
        },
    )


class TestJobAccess(unittest.TestCase):
    def setUp(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.reviews = iter(["first", "second"])
        self.output = io.StringIO()

    def exercise(self, *replies: httpx2.Response | httpx2.ReadTimeout) -> None:
        pending = iter(replies)

        def respond(request: httpx2.Request) -> httpx2.Response:
            self.requests.append(request)
            response = next(pending)
            if isinstance(response, httpx2.ReadTimeout):
                raise response
            return response

        with (
            OpenAI(
                api_key="synthetic-key",
                project="synthetic-project",
                base_url="https://synthetic.invalid/v1",
                http_client=httpx2.Client(transport=httpx2.MockTransport(respond), trust_env=False),
            ) as client,
            redirect_stdout(self.output),
        ):
            run_job(client, model="chosen", reviews=self.reviews)

    def test_conflicting_project_stops_before_sample(self) -> None:
        for name in ("OpenAI-Project", "openai-project"):
            with (
                self.subTest(header=name),
                patch.dict("os.environ", {"OPENAI_CUSTOM_HEADERS": f"{name}: other-project"}, clear=True),
                patch("builtins.input", return_value="run") as approve,
            ):
                with self.assertRaisesRegex(SystemExit, "OPENAI_PROJECT_ID") as stopped:
                    self.exercise(reply(), reply(), reply())
                approve.assert_not_called()
                self.assertNotIn("other-project", str(stopped.exception))
                self.assertNotIn("synthetic-project", str(stopped.exception))
                self.assertEqual(self.requests, [])
                self.assertEqual(self.output.getvalue(), "")
        self.assertEqual(list(self.reviews), ["first", "second"])

    def test_matching_project_keeps_other_headers(self) -> None:
        with (
            patch.dict(
                "os.environ",
                {"OPENAI_CUSTOM_HEADERS": "OpenAI-Project: synthetic-project\nX-Probe: keep"},
                clear=True,
            ),
            patch("builtins.input", return_value="run") as approve,
        ):
            self.exercise(reply(), reply(), reply())
        approve.assert_called_once()
        self.assertEqual(len(self.requests), 3)
        for request in self.requests:
            self.assertEqual(request.headers.get_list("OpenAI-Project"), ["synthetic-project"])
            self.assertEqual(request.headers["X-Probe"], "keep")

    def test_unusable_sample_never_reaches_approval(self) -> None:
        refusal = {**message(""), "content": [{"type": "refusal", "refusal": "private"}]}
        cases: list[tuple[httpx2.Response | httpx2.ReadTimeout, type[BaseException]]] = [
            (httpx2.Response(403, json={"error": {"message": "denied"}}), PermissionDeniedError),
            (httpx2.ReadTimeout("timeout"), APITimeoutError),
            (reply(model="other"), SystemExit),
            (reply(status="incomplete", incomplete_details={"reason": "max_output_tokens"}), SystemExit),
            (reply(output=[message("negative")]), SystemExit),
            (reply(output=[message("positive", "commentary")]), SystemExit),
            (reply(output=[message("positive", "commentary"), refusal]), SystemExit),
            (reply(output=[message("positive"), {"type": "function_call", "name": "test"}]), SystemExit),
            (reply(output=[message("private")]), SystemExit),
            (reply(usage={"input_tokens": 10, "output_tokens": 0, "total_tokens": 10}), SystemExit),
            (reply(usage={"input_tokens": 10, "output_tokens": 1, "total_tokens": 12}), SystemExit),
        ]
        for response, error in cases:
            with self.subTest(response=response), patch("builtins.input", return_value="run") as approve:
                with self.assertRaises(error) as stopped:
                    self.exercise(response)
                self.assertFalse(approve.called)
                self.assertNotIn("private", str(stopped.exception) + self.output.getvalue())
        self.assertEqual(len(self.requests), len(cases))
        self.assertEqual(list(self.reviews), ["first", "second"])

    def test_declined_or_interrupted_approval_leaves_queue_intact(self) -> None:
        for interruption in (None, EOFError, KeyboardInterrupt):
            with patch("builtins.input", return_value="no", side_effect=interruption):
                with self.assertRaisesRegex(SystemExit, "before reading the queue"):
                    self.exercise(reply())
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(list(self.reviews), ["first", "second"])

    def test_approval_keeps_the_job_scope_and_budget(self) -> None:
        reasoning = {"type": "reasoning", "id": "rs_test", "summary": []}
        sample = reply(output=[reasoning, message("private", "commentary"), message("positive", "final_answer")])
        with patch("builtins.input", return_value="run") as approve:
            self.exercise(sample, reply(), reply(output=[message("negative")]))
        approve.assert_called_once()
        self.assertNotIn("private", self.output.getvalue())
        bodies = [json.loads(request.content) for request in self.requests]
        self.assertEqual([body["input"] for body in bodies], ["I loved it.", "first", "second"])
        for request, body in zip(self.requests, bodies, strict=True):
            self.assertEqual(request.url.path, "/v1/responses")
            self.assertEqual(request.headers["authorization"], "Bearer synthetic-key")
            self.assertEqual(request.headers["OpenAI-Project"], "synthetic-project")
            self.assertEqual(body["model"], "chosen")
            self.assertEqual(body["max_output_tokens"], 256)
            self.assertNotIn("service_tier", body)
            self.assertEqual(body, {**bodies[0], "input": body["input"]})
