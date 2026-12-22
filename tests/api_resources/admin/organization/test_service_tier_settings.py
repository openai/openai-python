# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import os
from typing import Any, cast

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.utils import assert_matches_type
from openai.types.admin.organization import OrganizationServiceTierSettings

base_url = os.environ.get("TEST_API_BASE_URL", "http://127.0.0.1:4010")


class TestServiceTierSettings:
    parametrize = pytest.mark.parametrize("client", [False, True], indirect=True, ids=["loose", "strict"])

    @parametrize
    def test_method_retrieve(self, client: OpenAI) -> None:
        service_tier_setting = client.admin.organization.service_tier_settings.retrieve()
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    def test_raw_response_retrieve(self, client: OpenAI) -> None:
        response = client.admin.organization.service_tier_settings.with_raw_response.retrieve()

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        service_tier_setting = response.parse()
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    def test_streaming_response_retrieve(self, client: OpenAI) -> None:
        with client.admin.organization.service_tier_settings.with_streaming_response.retrieve() as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            service_tier_setting = response.parse()
            assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_update(self, client: OpenAI) -> None:
        service_tier_setting = client.admin.organization.service_tier_settings.update(
            enabled_tiers="all",
        )
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    def test_method_update_with_all_params(self, client: OpenAI) -> None:
        service_tier_setting = client.admin.organization.service_tier_settings.update(
            enabled_tiers="all",
        )
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    def test_raw_response_update(self, client: OpenAI) -> None:
        response = client.admin.organization.service_tier_settings.with_raw_response.update(
            enabled_tiers="all",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        service_tier_setting = response.parse()
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    def test_streaming_response_update(self, client: OpenAI) -> None:
        with client.admin.organization.service_tier_settings.with_streaming_response.update(
            enabled_tiers="all",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            service_tier_setting = response.parse()
            assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

        assert cast(Any, response.is_closed) is True


class TestAsyncServiceTierSettings:
    parametrize = pytest.mark.parametrize(
        "async_client", [False, True, {"http_client": "aiohttp"}], indirect=True, ids=["loose", "strict", "aiohttp"]
    )

    @parametrize
    async def test_method_retrieve(self, async_client: AsyncOpenAI) -> None:
        service_tier_setting = await async_client.admin.organization.service_tier_settings.retrieve()
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    async def test_raw_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.admin.organization.service_tier_settings.with_raw_response.retrieve()

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        service_tier_setting = response.parse()
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    async def test_streaming_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        async with async_client.admin.organization.service_tier_settings.with_streaming_response.retrieve() as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            service_tier_setting = await response.parse()
            assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_update(self, async_client: AsyncOpenAI) -> None:
        service_tier_setting = await async_client.admin.organization.service_tier_settings.update(
            enabled_tiers="all",
        )
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    async def test_method_update_with_all_params(self, async_client: AsyncOpenAI) -> None:
        service_tier_setting = await async_client.admin.organization.service_tier_settings.update(
            enabled_tiers="all",
        )
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    async def test_raw_response_update(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.admin.organization.service_tier_settings.with_raw_response.update(
            enabled_tiers="all",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        service_tier_setting = response.parse()
        assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

    @parametrize
    async def test_streaming_response_update(self, async_client: AsyncOpenAI) -> None:
        async with async_client.admin.organization.service_tier_settings.with_streaming_response.update(
            enabled_tiers="all",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            service_tier_setting = await response.parse()
            assert_matches_type(OrganizationServiceTierSettings, service_tier_setting, path=["response"])

        assert cast(Any, response.is_closed) is True
