"""Run with python -m examples.responses.client_side_video_understanding."""

import os
import argparse
from pathlib import Path

from openai import OpenAI, APIStatusError, APIConnectionError

from . import ask_video


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask a question about a trusted local video.")
    parser.add_argument("video", type=Path, help="Path to a trusted video file")
    parser.add_argument("question", help="Question to ask about the video")
    parser.add_argument("--model", default=os.getenv("OPENAI_VIDEO_MODEL"), help="Model with video_read access")
    args = parser.parse_args()
    if not args.model:
        parser.error("Pass --model or set OPENAI_VIDEO_MODEL to a model that supports video_read.")
    if not os.getenv("OPENAI_API_KEY"):
        parser.error("Set OPENAI_API_KEY to your project's API key.")

    try:
        with OpenAI() as client:
            print(ask_video(client, args.video, args.question, model=args.model))
    except APIStatusError as error:
        parser.exit(1, f"Responses returned HTTP {error.status_code}. Request ID: {error.request_id}\n")
    except APIConnectionError:
        parser.exit(1, "Could not connect to the Responses API.\n")
    except (ValueError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
