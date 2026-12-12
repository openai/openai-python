"""Run offline with python examples/retries.py. No API key or network access required."""

import httpx2

from openai import OpenAI, RetryEvent, CallFinishedEvent


def on_retry(event: RetryEvent) -> None:
    print(
        f"{event.call_id} HTTP {event.status_code} on attempt {event.attempt}. "
        f"Waiting {event.planned_delay:.3f}s ({event.delay_source}) before attempt "
        f"{event.next_attempt} of {event.max_attempts}."
    )


def on_call_finished(event: CallFinishedEvent) -> None:
    print(
        f"{event.call_id} {event.outcome} after {event.attempts_sent} attempts. "
        f"Waited {event.total_wait:.3f}s of {event.elapsed:.3f}s."
    )


def main() -> None:
    responses = iter(
        [
            httpx2.Response(429, headers={"retry-after-ms": "10", "x-request-id": "req_limit"}),
            httpx2.Response(503, headers={"retry-after": "0.02", "x-request-id": "req_busy"}),
            httpx2.Response(200, json={"object": "list", "data": []}, headers={"x-request-id": "req_ok"}),
        ]
    )
    transport = httpx2.MockTransport(lambda _request: next(responses))
    with OpenAI(
        api_key="synthetic-key",
        base_url="https://retry.test/v1",
        http_client=httpx2.Client(transport=transport, trust_env=False),
        on_retry=on_retry,
        on_call_finished=on_call_finished,
    ) as client:
        response = client.models.with_raw_response.list()
        models = response.parse()
        # This summary is available even if you omit both callbacks.
        if summary := response.call_summary:
            print(f"Received {len(models.data)} models after {summary.retries_sent} retries ({summary.request_id}).")


if __name__ == "__main__":
    main()
