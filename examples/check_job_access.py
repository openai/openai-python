"""Check one synthetic review before sending the rest of a Responses job."""

import os
import sys
from collections.abc import Iterable

from openai import OpenAI, NotFoundError, APIStatusError, APITimeoutError, AuthenticationError, PermissionDeniedError
from openai.types.responses import ResponseUsage

MAX_OUTPUT_TOKENS = 256


def run_job(client: OpenAI, *, model: str, reviews: Iterable[str]) -> None:
    if not model.strip():
        raise SystemExit("Choose a model explicitly.")

    # Use the same job credentials, endpoint, and settings for every request.
    job = client.with_options(max_retries=0, timeout=30.0)
    if job.project is not None and any(
        name.lower() == "openai-project" and value != job.project for name, value in job.default_headers.items()
    ):
        raise SystemExit(
            "Check OPENAI_PROJECT_ID and the OpenAI-Project header. They must match before sending a sample."
        )
    create = job.responses.create

    def classify(review: str) -> tuple[str, ResponseUsage]:
        result = create(
            model=model,
            instructions="Classify the review. Reply with only positive or negative.",
            input=review,
            max_output_tokens=MAX_OUTPUT_TOKENS,
            store=False,
        )
        if result.model != model:
            raise SystemExit("The API reported a different model ID. Check for an alias and verify the exact ID.")
        if result.status != "completed" or result.error is not None or result.incomplete_details is not None:
            raise SystemExit("The request did not return a complete label.")

        # output_text combines messages and skips refusals. Require one final text answer.
        labels: list[str] = []
        for item in result.output:
            if item.type == "reasoning" and item.status in (None, "completed"):
                continue
            if (
                item.type != "message"
                or item.role != "assistant"
                or item.status != "completed"
                or item.phase not in (None, "commentary", "final_answer")
                or len(item.content) != 1
                or item.content[0].type != "output_text"
            ):
                raise SystemExit("Expected a completed assistant text message.")
            if item.phase != "commentary":
                labels.append(item.content[0].text.strip())
        if len(labels) != 1 or labels[0] not in ("positive", "negative"):
            raise SystemExit("The request did not return a complete label.")

        usage = result.usage
        if (
            usage is None
            or any(type(n) is not int or n <= 0 for n in (usage.input_tokens, usage.output_tokens, usage.total_tokens))
            or usage.output_tokens > MAX_OUTPUT_TOKENS
            or usage.total_tokens != usage.input_tokens + usage.output_tokens
        ):
            raise SystemExit("Could not verify the token usage.")
        return labels[0], usage

    # Keep the sample separate so a failed check never reads a queued item.
    sample, usage = classify("I loved it.")
    if sample != "positive":
        raise SystemExit("The sample label was incorrect.")

    print(f"Sample returned positive. Used {usage.input_tokens} input and {usage.output_tokens} output tokens.")
    try:
        approved = input("Check the result and cost. Type run to send the remaining requests. ") == "run"
    except (EOFError, KeyboardInterrupt):
        approved = False
    if not approved:
        raise SystemExit("Stopped before reading the queue.")

    for review in reviews:
        label, _ = classify(review)
        print(label)


if __name__ == "__main__":
    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Pass --live to send a billable sample request.")
    if not all(os.environ.get(name, "").strip() for name in ("OPENAI_API_KEY", "OPENAI_PROJECT_ID", "OPENAI_MODEL")):
        raise SystemExit("Set OPENAI_API_KEY, OPENAI_PROJECT_ID and OPENAI_MODEL for this job.")

    try:
        with OpenAI() as client:
            run_job(client, model=os.environ["OPENAI_MODEL"], reviews=["Great service.", "Very disappointing."])
    except AuthenticationError:
        raise SystemExit("The API rejected the job's credentials.") from None
    except PermissionDeniedError:
        raise SystemExit("Access denied. Check the job's key and project permissions.") from None
    except NotFoundError:
        raise SystemExit("Check the endpoint and model ID. The model may be unavailable to this project.") from None
    except (APITimeoutError, APIStatusError) as error:
        if isinstance(error, APITimeoutError) or error.status_code in (408, 504):
            raise SystemExit("Timed out. The request may have run. Check its outcome before trying again.") from None
        raise SystemExit(f"HTTP {error.status_code}. Check the request outcome before trying again.") from None
    except Exception:
        # Raw exceptions can include private request or response data.
        raise SystemExit("Stopped. Check the request outcome before trying again.") from None
