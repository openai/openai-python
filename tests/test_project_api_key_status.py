import httpx2 as httpx

from openai import OpenAI


def test_project_api_key_status_wire() -> None:
    key = {
        "object": "organization.project.api_key",
        "redacted_value": "example-only",
        "name": "Synthetic key",
        "created_at": 1711471533,
        "last_used_at": 1711471534,
        "id": "key_test",
        "owner_project_access": "active",
        "owner": {
            "type": "user",
            "user": {
                "id": "user_test",
                "name": "Example User",
                "email": "user@example.invalid",
                "role": "owner",
                "created_at": 1711471533,
            },
        },
    }
    populated = {**key, "status": "inactive", "deleted_at": 1711888017}
    explicit_null = {**key, "status": "active", "deleted_at": None}
    replies = iter(
        [
            ("/organization/projects/proj_test/api_keys/key_test", {"include_disabled": "true"}, populated),
            ("/organization/projects/proj_test/api_keys/key_test", {"include_disabled": "false"}, explicit_null),
            ("/organization/projects/proj_test/api_keys/key_test", {}, key),
            (
                "/organization/projects/proj_test/api_keys",
                {"status": "inactive"},
                {
                    "object": "list",
                    "data": [populated],
                    "first_id": "key_test",
                    "last_id": "key_test",
                    "has_more": False,
                },
            ),
        ]
    )

    def handle(request: httpx.Request) -> httpx.Response:
        path, query, payload = next(replies)
        assert request.method == "GET" and request.url.path == path
        assert dict(request.url.params) == query
        assert request.headers["Authorization"] == "Bearer synthetic-admin-key"
        return httpx.Response(200, json=payload)

    with OpenAI(
        base_url="https://example.invalid",
        api_key="synthetic-key",
        admin_api_key="synthetic-admin-key",
        http_client=httpx.Client(transport=httpx.MockTransport(handle)),
        max_retries=0,
        _strict_response_validation=True,
    ) as client:
        keys = client.admin.organization.projects.api_keys
        row = keys.retrieve("key_test", project_id="proj_test", include_disabled=True)
        assert row.status == "inactive" and row.deleted_at == 1711888017
        row = keys.retrieve("key_test", project_id="proj_test", include_disabled=False)
        assert row.status == "active" and row.deleted_at is None and "deleted_at" in row.model_fields_set
        row = keys.retrieve("key_test", project_id="proj_test")
        assert row.status is None and row.deleted_at is None
        assert not {"status", "deleted_at"} & row.model_fields_set
        row = keys.list("proj_test", status="inactive").data[0]
        assert row.status == "inactive" and row.deleted_at == 1711888017
    assert next(replies, None) is None
