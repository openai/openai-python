# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import os
from typing import Any, cast

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.utils import assert_matches_type
from openai.pagination import SyncTokenPage, AsyncTokenPage
from openai.types.beta.agents import HistoryStore, HistoryStoreDeleted

base_url = os.environ.get("TEST_API_BASE_URL", "http://127.0.0.1:4010")


class TestHistoryStores:
    parametrize = pytest.mark.parametrize("client", [False, True], indirect=True, ids=["loose", "strict"])

    @parametrize
    def test_method_create(self, client: OpenAI) -> None:
        history_store = client.beta.agents.history_stores.create()
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    def test_method_create_with_all_params(self, client: OpenAI) -> None:
        history_store = client.beta.agents.history_stores.create(
            metadata={"foo": "string"},
            name="name",
        )
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    def test_raw_response_create(self, client: OpenAI) -> None:
        response = client.beta.agents.history_stores.with_raw_response.create()

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    def test_streaming_response_create(self, client: OpenAI) -> None:
        with client.beta.agents.history_stores.with_streaming_response.create() as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = response.parse()
            assert_matches_type(HistoryStore, history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_retrieve(self, client: OpenAI) -> None:
        history_store = client.beta.agents.history_stores.retrieve(
            "store_id",
        )
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    def test_raw_response_retrieve(self, client: OpenAI) -> None:
        response = client.beta.agents.history_stores.with_raw_response.retrieve(
            "store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    def test_streaming_response_retrieve(self, client: OpenAI) -> None:
        with client.beta.agents.history_stores.with_streaming_response.retrieve(
            "store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = response.parse()
            assert_matches_type(HistoryStore, history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_retrieve(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            client.beta.agents.history_stores.with_raw_response.retrieve(
                "",
            )

    @parametrize
    def test_method_update(self, client: OpenAI) -> None:
        history_store = client.beta.agents.history_stores.update(
            store_id="store_id",
        )
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    def test_method_update_with_all_params(self, client: OpenAI) -> None:
        history_store = client.beta.agents.history_stores.update(
            store_id="store_id",
            metadata={"foo": "string"},
            name="name",
        )
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    def test_raw_response_update(self, client: OpenAI) -> None:
        response = client.beta.agents.history_stores.with_raw_response.update(
            store_id="store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    def test_streaming_response_update(self, client: OpenAI) -> None:
        with client.beta.agents.history_stores.with_streaming_response.update(
            store_id="store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = response.parse()
            assert_matches_type(HistoryStore, history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_update(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            client.beta.agents.history_stores.with_raw_response.update(
                store_id="",
            )

    @parametrize
    def test_method_list(self, client: OpenAI) -> None:
        history_store = client.beta.agents.history_stores.list()
        assert_matches_type(SyncTokenPage[HistoryStore], history_store, path=["response"])

    @parametrize
    def test_method_list_with_all_params(self, client: OpenAI) -> None:
        history_store = client.beta.agents.history_stores.list(
            limit=1,
            page="page",
        )
        assert_matches_type(SyncTokenPage[HistoryStore], history_store, path=["response"])

    @parametrize
    def test_raw_response_list(self, client: OpenAI) -> None:
        response = client.beta.agents.history_stores.with_raw_response.list()

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(SyncTokenPage[HistoryStore], history_store, path=["response"])

    @parametrize
    def test_streaming_response_list(self, client: OpenAI) -> None:
        with client.beta.agents.history_stores.with_streaming_response.list() as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = response.parse()
            assert_matches_type(SyncTokenPage[HistoryStore], history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_delete(self, client: OpenAI) -> None:
        history_store = client.beta.agents.history_stores.delete(
            "store_id",
        )
        assert_matches_type(HistoryStoreDeleted, history_store, path=["response"])

    @parametrize
    def test_raw_response_delete(self, client: OpenAI) -> None:
        response = client.beta.agents.history_stores.with_raw_response.delete(
            "store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(HistoryStoreDeleted, history_store, path=["response"])

    @parametrize
    def test_streaming_response_delete(self, client: OpenAI) -> None:
        with client.beta.agents.history_stores.with_streaming_response.delete(
            "store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = response.parse()
            assert_matches_type(HistoryStoreDeleted, history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_delete(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            client.beta.agents.history_stores.with_raw_response.delete(
                "",
            )


class TestAsyncHistoryStores:
    parametrize = pytest.mark.parametrize(
        "async_client", [False, True, {"http_client": "aiohttp"}], indirect=True, ids=["loose", "strict", "aiohttp"]
    )

    @parametrize
    async def test_method_create(self, async_client: AsyncOpenAI) -> None:
        history_store = await async_client.beta.agents.history_stores.create()
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    async def test_method_create_with_all_params(self, async_client: AsyncOpenAI) -> None:
        history_store = await async_client.beta.agents.history_stores.create(
            metadata={"foo": "string"},
            name="name",
        )
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    async def test_raw_response_create(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.history_stores.with_raw_response.create()

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    async def test_streaming_response_create(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.history_stores.with_streaming_response.create() as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = await response.parse()
            assert_matches_type(HistoryStore, history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_retrieve(self, async_client: AsyncOpenAI) -> None:
        history_store = await async_client.beta.agents.history_stores.retrieve(
            "store_id",
        )
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    async def test_raw_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.history_stores.with_raw_response.retrieve(
            "store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    async def test_streaming_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.history_stores.with_streaming_response.retrieve(
            "store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = await response.parse()
            assert_matches_type(HistoryStore, history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_retrieve(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            await async_client.beta.agents.history_stores.with_raw_response.retrieve(
                "",
            )

    @parametrize
    async def test_method_update(self, async_client: AsyncOpenAI) -> None:
        history_store = await async_client.beta.agents.history_stores.update(
            store_id="store_id",
        )
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    async def test_method_update_with_all_params(self, async_client: AsyncOpenAI) -> None:
        history_store = await async_client.beta.agents.history_stores.update(
            store_id="store_id",
            metadata={"foo": "string"},
            name="name",
        )
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    async def test_raw_response_update(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.history_stores.with_raw_response.update(
            store_id="store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(HistoryStore, history_store, path=["response"])

    @parametrize
    async def test_streaming_response_update(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.history_stores.with_streaming_response.update(
            store_id="store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = await response.parse()
            assert_matches_type(HistoryStore, history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_update(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            await async_client.beta.agents.history_stores.with_raw_response.update(
                store_id="",
            )

    @parametrize
    async def test_method_list(self, async_client: AsyncOpenAI) -> None:
        history_store = await async_client.beta.agents.history_stores.list()
        assert_matches_type(AsyncTokenPage[HistoryStore], history_store, path=["response"])

    @parametrize
    async def test_method_list_with_all_params(self, async_client: AsyncOpenAI) -> None:
        history_store = await async_client.beta.agents.history_stores.list(
            limit=1,
            page="page",
        )
        assert_matches_type(AsyncTokenPage[HistoryStore], history_store, path=["response"])

    @parametrize
    async def test_raw_response_list(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.history_stores.with_raw_response.list()

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(AsyncTokenPage[HistoryStore], history_store, path=["response"])

    @parametrize
    async def test_streaming_response_list(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.history_stores.with_streaming_response.list() as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = await response.parse()
            assert_matches_type(AsyncTokenPage[HistoryStore], history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_delete(self, async_client: AsyncOpenAI) -> None:
        history_store = await async_client.beta.agents.history_stores.delete(
            "store_id",
        )
        assert_matches_type(HistoryStoreDeleted, history_store, path=["response"])

    @parametrize
    async def test_raw_response_delete(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.history_stores.with_raw_response.delete(
            "store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        history_store = response.parse()
        assert_matches_type(HistoryStoreDeleted, history_store, path=["response"])

    @parametrize
    async def test_streaming_response_delete(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.history_stores.with_streaming_response.delete(
            "store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            history_store = await response.parse()
            assert_matches_type(HistoryStoreDeleted, history_store, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_delete(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            await async_client.beta.agents.history_stores.with_raw_response.delete(
                "",
            )
