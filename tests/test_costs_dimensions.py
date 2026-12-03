from __future__ import annotations

import httpx2

from openai import OpenAI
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
                                "token_type": "input_cache_write_30m",
                            },
                            {"object": "organization.costs.result", "model": None, "token_type": None},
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
    assert populated.model == "distinct-billed-model"
    assert populated.token_type == "input_cache_write_30m"
    assert explicit_null.model is None and explicit_null.token_type is None
    assert {"model", "token_type"} <= explicit_null.model_dump(exclude_unset=True).keys()
    assert omitted.model is None and omitted.token_type is None
    assert {"model", "token_type"}.isdisjoint(omitted.model_dump(exclude_unset=True))
