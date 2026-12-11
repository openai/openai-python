# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import os
from typing import Any, cast

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.utils import assert_matches_type
from openai.types.admin.organization.projects import ProjectTextWatermarking

base_url = os.environ.get("TEST_API_BASE_URL", "http://127.0.0.1:4010")


class TestTextWatermarking:
    parametrize = pytest.mark.parametrize("client", [False, True], indirect=True, ids=["loose", "strict"])

    @parametrize
    def test_method_retrieve(self, client: OpenAI) -> None:
        text_watermarking = client.admin.organization.projects.text_watermarking.retrieve(
            "proj_123",
        )
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    def test_raw_response_retrieve(self, client: OpenAI) -> None:
        response = client.admin.organization.projects.text_watermarking.with_raw_response.retrieve(
            "proj_123",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        text_watermarking = response.parse()
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    def test_streaming_response_retrieve(self, client: OpenAI) -> None:
        with client.admin.organization.projects.text_watermarking.with_streaming_response.retrieve(
            "proj_123",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            text_watermarking = response.parse()
            assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_retrieve(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `project_id` but received ''"):
            client.admin.organization.projects.text_watermarking.with_raw_response.retrieve(
                "",
            )

    @parametrize
    def test_method_update(self, client: OpenAI) -> None:
        text_watermarking = client.admin.organization.projects.text_watermarking.update(
            project_id="proj_123",
        )
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    def test_method_update_with_all_params(self, client: OpenAI) -> None:
        text_watermarking = client.admin.organization.projects.text_watermarking.update(
            project_id="proj_123",
            enabled_model_ids=["model-id"],
            source="project_override",
        )
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    def test_raw_response_update(self, client: OpenAI) -> None:
        response = client.admin.organization.projects.text_watermarking.with_raw_response.update(
            project_id="proj_123",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        text_watermarking = response.parse()
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    def test_streaming_response_update(self, client: OpenAI) -> None:
        with client.admin.organization.projects.text_watermarking.with_streaming_response.update(
            project_id="proj_123",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            text_watermarking = response.parse()
            assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_update(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `project_id` but received ''"):
            client.admin.organization.projects.text_watermarking.with_raw_response.update(
                project_id="",
            )


class TestAsyncTextWatermarking:
    parametrize = pytest.mark.parametrize(
        "async_client", [False, True, {"http_client": "aiohttp"}], indirect=True, ids=["loose", "strict", "aiohttp"]
    )

    @parametrize
    async def test_method_retrieve(self, async_client: AsyncOpenAI) -> None:
        text_watermarking = await async_client.admin.organization.projects.text_watermarking.retrieve(
            "proj_123",
        )
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    async def test_raw_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.admin.organization.projects.text_watermarking.with_raw_response.retrieve(
            "proj_123",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        text_watermarking = response.parse()
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    async def test_streaming_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        async with async_client.admin.organization.projects.text_watermarking.with_streaming_response.retrieve(
            "proj_123",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            text_watermarking = await response.parse()
            assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_retrieve(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `project_id` but received ''"):
            await async_client.admin.organization.projects.text_watermarking.with_raw_response.retrieve(
                "",
            )

    @parametrize
    async def test_method_update(self, async_client: AsyncOpenAI) -> None:
        text_watermarking = await async_client.admin.organization.projects.text_watermarking.update(
            project_id="proj_123",
        )
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    async def test_method_update_with_all_params(self, async_client: AsyncOpenAI) -> None:
        text_watermarking = await async_client.admin.organization.projects.text_watermarking.update(
            project_id="proj_123",
            enabled_model_ids=["model-id"],
            source="project_override",
        )
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    async def test_raw_response_update(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.admin.organization.projects.text_watermarking.with_raw_response.update(
            project_id="proj_123",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        text_watermarking = response.parse()
        assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

    @parametrize
    async def test_streaming_response_update(self, async_client: AsyncOpenAI) -> None:
        async with async_client.admin.organization.projects.text_watermarking.with_streaming_response.update(
            project_id="proj_123",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            text_watermarking = await response.parse()
            assert_matches_type(ProjectTextWatermarking, text_watermarking, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_update(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `project_id` but received ''"):
            await async_client.admin.organization.projects.text_watermarking.with_raw_response.update(
                project_id="",
            )
