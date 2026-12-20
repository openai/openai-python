from __future__ import annotations

import httpx2
import pytest

from openai import OpenAI, AsyncOpenAI
from openai.types.admin.organization.usage_costs_response import DataResultOrganizationCostsResult


def test_costs_dimensions() -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "GET"
        assert request.url.path == "/organization/costs"
        assert request.url.params["start_time"] == "0"
        return httpx2.Response(
            200,
            json={
                "object": "page",
                "data": [
                    {
                        "object": "bucket",
                        "start_time": 0,
                        "end_time": 60,
                        "results": [
                            {
                                "object": "organization.costs.result",
                                "model": "distinct-billed-model",
                                "model_family": "example-family",
                                "token_type": "input_cache_write_30m",
                            },
                            {
                                "object": "organization.costs.result",
                                "model": None,
                                "model_family": None,
                                "token_type": None,
                            },
                            {"object": "organization.costs.result"},
                        ],
                    }
                ],
                "has_more": False,
                "next_page": None,
            },
        )

    with OpenAI(
        admin_api_key="fake-admin-key",
        base_url="https://example.test",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(respond)),
    ) as client:
        page = client.admin.organization.usage.costs(start_time=0)

    populated, explicit_null, omitted = page.data[0].results
    assert isinstance(populated, DataResultOrganizationCostsResult)
    assert isinstance(explicit_null, DataResultOrganizationCostsResult)
    assert isinstance(omitted, DataResultOrganizationCostsResult)
    assert populated.api_model_family == "example-family"
    assert explicit_null.api_model_family is None
    assert "api_model_family" in explicit_null.model_fields_set
    assert "api_model_family" not in omitted.model_fields_set
    assert populated.model == "distinct-billed-model"
    assert populated.token_type == "input_cache_write_30m"
    assert explicit_null.model is None and explicit_null.token_type is None
    assert {"model", "token_type"} <= explicit_null.model_dump(exclude_unset=True).keys()
    assert omitted.model is None and omitted.token_type is None
    assert {"model", "token_type"}.isdisjoint(omitted.model_dump(exclude_unset=True))


def _costs_transport(queries: list[httpx2.QueryParams]) -> httpx2.MockTransport:
    def respond(request: httpx2.Request) -> httpx2.Response:
        queries.append(request.url.params)
        return httpx2.Response(200, json={"object": "page", "data": [], "has_more": False})

    return httpx2.MockTransport(respond)


def _check_family_queries(queries: list[httpx2.QueryParams]) -> None:
    omitted, single, multiple = queries
    assert "model_families" not in omitted and "model_families[]" not in omitted
    assert single.get_list("model_families") == ["a"]
    assert multiple.get_list("model_families[]") == ["a", "b"]


def test_costs_model_family_filter() -> None:
    queries: list[httpx2.QueryParams] = []
    with OpenAI(
        admin_api_key="test-admin-key", http_client=httpx2.Client(transport=_costs_transport(queries))
    ) as client:
        costs = client.admin.organization.usage.costs
        with pytest.raises(ValueError, match="model_families"):
            costs(start_time=0, model_families=[])
        assert not queries
        costs(start_time=0)
        costs(start_time=0, model_families="a")
        costs(start_time=0, model_families=["a", "b"])
    _check_family_queries(queries)


async def test_async_costs_model_family_filter() -> None:
    queries: list[httpx2.QueryParams] = []
    async with AsyncOpenAI(
        admin_api_key="test-admin-key", http_client=httpx2.AsyncClient(transport=_costs_transport(queries))
    ) as client:
        costs = client.admin.organization.usage.costs
        with pytest.raises(ValueError, match="model_families"):
            await costs(start_time=0, model_families=[])
        assert not queries
        await costs(start_time=0)
        await costs(start_time=0, model_families="a")
        await costs(start_time=0, model_families=["a", "b"])
    _check_family_queries(queries)
