import httpx2 as httpx

from openai import OpenAI


def test_subagent_usage_on_list_and_retrieve() -> None:
    subagent = {
        "id": "sub_test",
        "object": "agent.session.subagent",
        "session_id": "session_test",
        "name": None,
        "instructions": None,
        "parent_agent_id": "parent_test",
        "status": "active",
        "opened_at": 42,
        "closed_at": None,
    }
    counts = {
        "input_tokens": 97,
        "input_tokens_details": {"cached_tokens": 13},
        "output_tokens": 31,
        "output_tokens_details": {"reasoning_tokens": 7},
        "total_tokens": 128,
    }
    populated = {**subagent, "usage": counts}
    explicit_null = {**subagent, "usage": None}
    records = [populated, explicit_null, subagent]
    page = {"object": "list", "data": records, "first_id": "sub_test", "last_id": "sub_test", "has_more": False}
    path = "/agents/sessions/session_test/subagents"
    replies = iter([(f"{path}/sub_test", record) for record in records] + [(path, page)])

    def handle(request: httpx.Request) -> httpx.Response:
        expected_path, body = next(replies)
        assert request.method == "GET" and request.url.path == expected_path
        assert request.headers["OpenAI-Beta"] == "agents=v1"
        return httpx.Response(200, json=body)

    with OpenAI(
        base_url="https://example.invalid",
        api_key="synthetic-key",
        http_client=httpx.Client(transport=httpx.MockTransport(handle)),
        max_retries=0,
        _strict_response_validation=True,
    ) as client:
        subagents = client.beta.agents.sessions.subagents
        retrieved = [subagents.retrieve("sub_test", session_id="session_test") for _ in records]
        listed = subagents.list("session_test").data
        for rows in (retrieved, listed):
            usage = rows[0].usage
            assert usage is not None and usage.model_dump() == counts
            assert rows[1].usage is None and "usage" in rows[1].model_fields_set
            assert rows[2].usage is None and "usage" not in rows[2].model_fields_set
    assert next(replies, None) is None


if __name__ == "__main__":
    test_subagent_usage_on_list_and_retrieve()
