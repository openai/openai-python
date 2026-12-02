import httpx2

from openai import OpenAI, AsyncOpenAI


def page_handler(request: httpx2.Request) -> httpx2.Response:
    assert request.url.params["enabled"] == "true"
    pages = {
        "": ([], "cursor/+"),
        "cursor/+": ([{"id": "first"}], "empty"),
        "empty": ([], "last"),
        "last": ([{"id": "second"}], None),
    }
    data, cursor = pages[request.url.params.get("page", "")]
    return httpx2.Response(200, json={"data": data, "has_more": cursor is not None, "next": cursor})


def test_empty_continuation() -> None:
    with OpenAI(
        admin_api_key="test", http_client=httpx2.Client(transport=httpx2.MockTransport(page_handler))
    ) as client:
        rules = client.admin.organization.health.alert_rules.list(enabled=True)
        assert [rule.id for rule in rules] == ["first", "second"]


async def test_empty_continuation_async() -> None:
    async with AsyncOpenAI(
        admin_api_key="test", http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(page_handler))
    ) as client:
        rules = client.admin.organization.projects.health.alert_rules.list("proj_owner", enabled=True)
        assert [rule.id async for rule in rules] == ["first", "second"]
