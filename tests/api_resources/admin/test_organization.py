# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import os
from typing import Any, cast

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.utils import assert_matches_type
from openai.types.admin import (
    OrganizationProfile,
)

base_url = os.environ.get("TEST_API_BASE_URL", "http://127.0.0.1:4010")


class TestOrganization:
    parametrize = pytest.mark.parametrize("client", [False, True], indirect=True, ids=["loose", "strict"])

    @parametrize
    def test_method_retrieve(self, client: OpenAI) -> None:
        organization = client.admin.organization.retrieve()
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    def test_raw_response_retrieve(self, client: OpenAI) -> None:
        response = client.admin.organization.with_raw_response.retrieve()

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        organization = response.parse()
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    def test_streaming_response_retrieve(self, client: OpenAI) -> None:
        with client.admin.organization.with_streaming_response.retrieve() as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            organization = response.parse()
            assert_matches_type(OrganizationProfile, organization, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_update_overload_1(self, client: OpenAI) -> None:
        organization = client.admin.organization.update(
            title="x",
        )
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    def test_method_update_with_all_params_overload_1(self, client: OpenAI) -> None:
        organization = client.admin.organization.update(
            title="x",
            description="description",
        )
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    def test_raw_response_update_overload_1(self, client: OpenAI) -> None:
        response = client.admin.organization.with_raw_response.update(
            title="x",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        organization = response.parse()
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    def test_streaming_response_update_overload_1(self, client: OpenAI) -> None:
        with client.admin.organization.with_streaming_response.update(
            title="x",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            organization = response.parse()
            assert_matches_type(OrganizationProfile, organization, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_update_overload_2(self, client: OpenAI) -> None:
        organization = client.admin.organization.update(
            description="description",
        )
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    def test_method_update_with_all_params_overload_2(self, client: OpenAI) -> None:
        organization = client.admin.organization.update(
            description="description",
            title="x",
        )
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    def test_raw_response_update_overload_2(self, client: OpenAI) -> None:
        response = client.admin.organization.with_raw_response.update(
            description="description",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        organization = response.parse()
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    def test_streaming_response_update_overload_2(self, client: OpenAI) -> None:
        with client.admin.organization.with_streaming_response.update(
            description="description",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            organization = response.parse()
            assert_matches_type(OrganizationProfile, organization, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_get_api_key_settings(self, client: OpenAI) -> None:
        pass

    @parametrize
    def test_method_get_service_tier_settings(self, client: OpenAI) -> None:
        pass

    @parametrize
    def test_method_update_api_key_settings(self, client: OpenAI) -> None:
        pass

    @parametrize
    def test_method_update_service_tier_settings(self, client: OpenAI) -> None:
        pass


class TestAsyncOrganization:
    parametrize = pytest.mark.parametrize(
        "async_client", [False, True, {"http_client": "aiohttp"}], indirect=True, ids=["loose", "strict", "aiohttp"]
    )

    @parametrize
    async def test_method_retrieve(self, async_client: AsyncOpenAI) -> None:
        organization = await async_client.admin.organization.retrieve()
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    async def test_raw_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.admin.organization.with_raw_response.retrieve()

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        organization = response.parse()
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    async def test_streaming_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        async with async_client.admin.organization.with_streaming_response.retrieve() as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            organization = await response.parse()
            assert_matches_type(OrganizationProfile, organization, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_update_overload_1(self, async_client: AsyncOpenAI) -> None:
        organization = await async_client.admin.organization.update(
            title="x",
        )
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    async def test_method_update_with_all_params_overload_1(self, async_client: AsyncOpenAI) -> None:
        organization = await async_client.admin.organization.update(
            title="x",
            description="description",
        )
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    async def test_raw_response_update_overload_1(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.admin.organization.with_raw_response.update(
            title="x",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        organization = response.parse()
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    async def test_streaming_response_update_overload_1(self, async_client: AsyncOpenAI) -> None:
        async with async_client.admin.organization.with_streaming_response.update(
            title="x",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            organization = await response.parse()
            assert_matches_type(OrganizationProfile, organization, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_update_overload_2(self, async_client: AsyncOpenAI) -> None:
        organization = await async_client.admin.organization.update(
            description="description",
        )
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    async def test_method_update_with_all_params_overload_2(self, async_client: AsyncOpenAI) -> None:
        organization = await async_client.admin.organization.update(
            description="description",
            title="x",
        )
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    async def test_raw_response_update_overload_2(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.admin.organization.with_raw_response.update(
            description="description",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        organization = response.parse()
        assert_matches_type(OrganizationProfile, organization, path=["response"])

    @parametrize
    async def test_streaming_response_update_overload_2(self, async_client: AsyncOpenAI) -> None:
        async with async_client.admin.organization.with_streaming_response.update(
            description="description",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            organization = await response.parse()
            assert_matches_type(OrganizationProfile, organization, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_get_api_key_settings(self, async_client: AsyncOpenAI) -> None:
        pass

    @parametrize
    async def test_method_get_service_tier_settings(self, async_client: AsyncOpenAI) -> None:
        pass

    @parametrize
    async def test_method_update_api_key_settings(self, async_client: AsyncOpenAI) -> None:
        pass

    @parametrize
    async def test_method_update_service_tier_settings(self, async_client: AsyncOpenAI) -> None:
        pass
