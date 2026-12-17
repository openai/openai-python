import asyncio
from typing import List

import rich
from pydantic import BaseModel

from openai import AsyncOpenAI


class Step(BaseModel):
    explanation: str
    output: str


class MathResponse(BaseModel):
    steps: List[Step]
    final_answer: str


async def main() -> None:
    client = AsyncOpenAI(max_retries=0)
    response_id = None
    last_sequence = -1

    # Resume once after an early, clean EOF or the simulated interruption below.
    for resumed in (False, True):
        if not resumed:
            stream = client.responses.stream(
                input="solve 8x + 31 = 2",
                model="gpt-6.2-sol",
                background=True,
                text_format=MathResponse,
            )
        else:
            if response_id is None:
                raise RuntimeError("Cannot resume without a response ID.")
            print("Resuming the background response.")
            stream = client.responses.stream(
                response_id=response_id,
                starting_after=last_sequence,
                text_format=MathResponse,
            )

        async with stream as events:
            async for event in events:
                if event.type in ("error", "response.failed", "response.incomplete"):
                    raise RuntimeError(f"Response ended with {event.type}.")
                sequence = getattr(event, "sequence_number", None)
                if type(sequence) is not int or sequence <= last_sequence:
                    raise RuntimeError("Missing or stale event cursor.")
                last_sequence = sequence

                if event.type in ("response.created", "response.queued", "response.in_progress", "response.completed"):
                    response = getattr(event, "response", None)
                    current_id = getattr(response, "id", None)
                    if not isinstance(current_id, str) or not current_id.strip():
                        raise RuntimeError("Missing response ID.")
                    if response_id is not None and response_id != current_id:
                        raise RuntimeError("Response ID changed.")
                    response_id = current_id

                if event.type == "response.completed":
                    result = event.response
                    if result.status not in (None, "completed") or result.error or result.incomplete_details:
                        raise RuntimeError("The response did not complete successfully.")
                    answer = result.output_parsed if result.output else None
                    if (
                        answer is None
                        or not answer.final_answer.strip()
                        or any(
                            part.type == "refusal"
                            for item in result.output
                            if item.type == "message"
                            for part in item.content
                        )
                    ):
                        raise RuntimeError("The model refused or returned no answer.")
                    rich.print(answer)
                    return

                if not resumed and sequence == 10:
                    break  # Simulate a disconnect, not a user stop.

    raise RuntimeError("The resumed stream ended before response.completed.")


if __name__ == "__main__":
    asyncio.run(main())
