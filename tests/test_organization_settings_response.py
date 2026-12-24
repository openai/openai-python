import json
import inspect
from typing import TYPE_CHECKING
from typing_extensions import get_overloads

import httpx2
import pytest

from openai import OpenAI, AsyncOpenAI, omit
from openai.resources.admin.organization import Organization, AsyncOrganization


@pytest.mark.parametrize("has_values", [True, False])
def test_organization_settings_nullable_response_values(has_values: bool) -> None:
    profile = {
        "title": "Synthetic organization",
        "name": "synthetic-organization",
        "description": "Synthetic organization description",
    }
    if not has_values:
        profile = dict.fromkeys(profile)
    creation = (
        {
            "service_account_keys": {"allowed": True},
            "user_owned_project_keys": {"allowed": False},
        }
        if has_values
        else None
    )
    responses = {
        "/v1/organization": {
            "object": "organization",
            "id": "org_synthetic",
            "created_at": 123,
            "personal": False,
            **profile,
        },
        "/v1/organization/api_key_settings": {"object": "organization.api_key_settings", "creation": creation},
    }
    requests: list[str] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "GET"
        assert request.headers["Authorization"] == "Bearer synthetic-admin-key"
        requests.append(request.url.path)
        return httpx2.Response(200, json=responses[request.url.path])

    with OpenAI(
        admin_api_key="synthetic-admin-key",
        base_url="https://example.test/v1",
        http_client=httpx2.Client(transport=httpx2.MockTransport(respond), trust_env=False),
        max_retries=0,
    ) as client:
        organization = client.admin.organization.retrieve()
        assert organization.title == profile["title"]
        assert organization.name == profile["name"]
        assert organization.description == profile["description"]
        settings = client.admin.organization.api_key_settings.retrieve()
        if has_values:
            assert settings.creation is not None
            assert settings.creation.service_account_keys.allowed is True
            assert settings.creation.user_owned_project_keys.allowed is False
        else:
            assert settings.creation is None

    assert requests == list(responses)


def profile_update_transport() -> tuple[httpx2.MockTransport, list[dict[str, str]]]:
    bodies: list[dict[str, str]] = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "POST"
        assert request.url.path == "/v1/organization"
        bodies.append(json.loads(request.content))
        return httpx2.Response(
            200,
            json={
                "object": "organization",
                "id": "org_synthetic",
                "created_at": 123,
                "personal": False,
                "name": "synthetic-organization",
                "title": "Synthetic organization",
                "description": "",
            },
        )

    return httpx2.MockTransport(respond), bodies


@pytest.mark.parametrize("resource", [Organization, AsyncOrganization])
def test_organization_update_overloads(resource: type[Organization] | type[AsyncOrganization]) -> None:
    overloads = get_overloads(resource.update)
    assert len(overloads) == 2
    assert all(inspect.iscoroutinefunction(stub) == (resource is AsyncOrganization) for stub in overloads)

    params = [inspect.signature(stub).parameters for stub in overloads]
    assert {(p["title"].default, p["description"].default) for p in params} == {
        (inspect.Parameter.empty, omit),
        (omit, inspect.Parameter.empty),
    }


def test_organization_update_requires_a_field_before_sending() -> None:
    transport, bodies = profile_update_transport()
    with OpenAI(
        admin_api_key="synthetic-admin-key",
        base_url="https://example.test/v1",
        http_client=httpx2.Client(transport=transport, trust_env=False),
    ) as client:
        with pytest.raises(TypeError, match="required arguments"):
            client.admin.organization.update()  # ty: ignore[no-matching-overload]
        assert bodies == []
        client.admin.organization.update(title="New title")
        client.admin.organization.update(description="")

    assert bodies == [{"title": "New title"}, {"description": ""}]


async def test_async_organization_update_requires_a_field_before_sending() -> None:
    transport, bodies = profile_update_transport()
    async with AsyncOpenAI(
        admin_api_key="synthetic-admin-key",
        base_url="https://example.test/v1",
        http_client=httpx2.AsyncClient(transport=transport, trust_env=False),
    ) as client:
        with pytest.raises(TypeError, match="required arguments"):
            await client.admin.organization.update()  # ty: ignore[no-matching-overload]
        assert bodies == []
        await client.admin.organization.update(description="")
        await client.admin.organization.update(title="New title", description="")

    assert bodies == [{"description": ""}, {"title": "New title", "description": ""}]


if TYPE_CHECKING:

    def check_creation_update_types(client: OpenAI) -> None:
        settings = client.admin.organization.api_key_settings
        settings.update(creation={})  # ty: ignore[invalid-argument-type]
        settings.update(creation={"service_account_keys": {"allowed": False}})
        settings.update(creation={"user_owned_project_keys": {"allowed": True}})
        settings.update(
            creation={
                "service_account_keys": {"allowed": False},
                "user_owned_project_keys": {"allowed": True},
            }
        )
