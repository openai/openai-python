from typing import List

import rich
from pydantic import BaseModel

from openai import OpenAI


class Step(BaseModel):
    explanation: str
    output: str


class MathResponse(BaseModel):
    steps: List[Step]
    final_answer: str


client = OpenAI(max_retries=0)

with client.responses.stream(
    input="solve 8x + 31 = 2",
    model="gpt-6.2-sol",
    text_format=MathResponse,
) as stream:
    for event in stream:
        if event.type in ("error", "response.failed", "response.incomplete"):
            raise RuntimeError(f"Response ended with {event.type}.")
        if event.type == "response.completed":
            result = event.response
            break
        if "output_text" in event.type:
            rich.print(event)
    else:
        raise RuntimeError("Stream ended before response.completed.")

if result.status not in (None, "completed") or result.error or result.incomplete_details:
    raise RuntimeError("The stream ended without a successful response.")
rich.print(result)
