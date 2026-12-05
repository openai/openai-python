from __future__ import annotations

import httpx2
import pytest

from openai import OpenAI, omit
from openai.types.admin.organization.usage_costs_response import DataResultOrganizationCostsResult
from openai.types.admin.organization.usage_completions_response import DataResultOrganizationUsageCompletionsResult


@pytest.mark.parametrize("costs", [True, False], ids=["costs", "completions"])
def test_completion_window(costs: bool) -> None:
    cursor = "next+/page=?&,"
    line_item = "example, input_tokens"

    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "GET"
        query = request.url.params
        assert query["start_time"] == "0"
        groups = query.get_list("group_by[]")
        if costs:
            assert request.url.path == "/organization/costs"
            row: dict[str, object] = {
                "object": "organization.costs.result",
                "amount": {"value": 0.06, "currency": "usd"},
                "line_item": line_item if groups else None,
                "project_id": None,
                "model": "example" if groups else None,
                "token_type": "input" if groups else None,
            }
            if groups:
                assert groups == ["line_item", "completion_window"]
                assert query.get_list("line_items[]") == [line_item]
        else:
            assert request.url.path == "/organization/usage/completions"
            row = {
                "object": "organization.usage.completions.result",
                "model": "example" if groups else None,
                "input_tokens": 100,
                "output_tokens": 5,
                "num_model_requests": 1,
            }
            if groups:
                assert groups == ["model", "completion_window"]

        next_page = None
        if not groups:
            rows = [{**row, "completion_window": None}, row]
        elif "page" in query:
            assert query["page"] == cursor
            rows = [{**row, "completion_window": "unlabeled"}]
        else:
            next_page = cursor
            rows = [{**row, "completion_window": w} for w in ("2h", "8h")]

        return httpx2.Response(
            200,
            json={
                "object": "page",
                "data": [{"object": "bucket", "start_time": 0, "end_time": 86400, "results": rows}],
                "has_more": next_page is not None,
                "next_page": next_page,
            },
        )

    with OpenAI(
        api_key="fake-project-key",
        admin_api_key="fake-admin-key",
        base_url="https://example.test",
        max_retries=0,
        http_client=httpx2.Client(transport=httpx2.MockTransport(respond)),
    ) as client:
        usage = client.admin.organization.usage
        windows = []
        page = None
        for _ in range(2):
            result = (
                usage.costs(
                    start_time=0,
                    group_by=["line_item", "completion_window"],
                    line_items=[line_item],
                    page=omit if page is None else page,
                )
                if costs
                else usage.completions(
                    start_time=0, group_by=["model", "completion_window"], page=omit if page is None else page
                )
            )
            for item in result.data[0].results:
                if costs:
                    assert isinstance(item, DataResultOrganizationCostsResult)
                    assert item.token_type == "input"
                else:
                    assert isinstance(item, DataResultOrganizationUsageCompletionsResult)
                assert item.model == "example"
                windows.append(item.completion_window)
            page = result.next_page
            assert result.has_more is (page is not None)
        assert windows == ["2h", "8h", "unlabeled"]
        assert page is None

        ungrouped = usage.costs(start_time=0) if costs else usage.completions(start_time=0)
        for item, present in zip(ungrouped.data[0].results, (True, False), strict=True):
            assert isinstance(item, (DataResultOrganizationCostsResult, DataResultOrganizationUsageCompletionsResult))
            assert item.completion_window is None
            assert ("completion_window" in item.model_dump(exclude_unset=True)) is present
