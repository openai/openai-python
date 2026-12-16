from __future__ import annotations

import httpx2 as httpx
import pytest

from openai import OpenAI


@pytest.mark.parametrize(("updated_at", "hint"), [(1744200712, "whsec_...3841"), (None, None)])
def test_organization_webhook_response(updated_at: int | None, hint: str | None) -> None:
    path = "/organization/webhook_endpoints"
    requests: list[tuple[str, str]] = []
    receiver = "https://example.invalid/webhook?token=synthetic-receiver"
    endpoint = {
        "object": "webhook_endpoint",
        "id": "whe_example",
        "created_at": 1744200000,
        "updated_at": updated_at,
        "signing_secret_hint": hint,
        "name": "Safety warnings",
        "url": receiver,
        "event_types": ["safety.warning_issued"],
    }

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path))
        assert request.headers["Authorization"] == "Bearer synthetic-admin-key"
        if request.method == "POST":
            return httpx.Response(200, json={**endpoint, "signing_secret": "synthetic-only"})
        return httpx.Response(200, json=endpoint)

    with OpenAI(
        base_url="https://example.invalid",
        api_key="synthetic-project-key",
        admin_api_key="synthetic-admin-key",
        http_client=httpx.Client(transport=httpx.MockTransport(handle)),
        _strict_response_validation=True,
    ) as client:
        webhooks = client.admin.organization.webhooks
        retrieved = webhooks.retrieve("whe_example")
        created = webhooks.create(
            name="Safety warnings",
            url=receiver,
            event_types=["safety.warning_issued"],
        )
        assert retrieved.updated_at == updated_at
        assert retrieved.signing_secret_hint == hint
        assert created.updated_at == updated_at
        assert created.signing_secret_hint == hint
        for endpoint_model in (retrieved, created):
            assert "synthetic-receiver" not in str(endpoint_model)
            assert "synthetic-receiver" not in repr(endpoint_model)
            assert endpoint_model.url == receiver
            assert endpoint_model.to_dict()["url"] == receiver
        assert created.signing_secret == "synthetic-only"
        assert created.to_dict()["signing_secret"] == "synthetic-only"
        assert "synthetic-only" not in str(created)
        assert "synthetic-only" not in repr(created)

    assert requests == [("GET", f"{path}/whe_example"), ("POST", path)]
