# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import os
from typing import Any, cast

import pytest

from openai import OpenAI, Stream as _Stream, AsyncOpenAI, AsyncStream as _AsyncStream
from tests.utils import assert_matches_type
from openai.types import ImagesResponse

base_url = os.environ.get("TEST_API_BASE_URL", "http://127.0.0.1:4010")


class TestImages:
    parametrize = pytest.mark.parametrize("client", [False, True], indirect=True, ids=["loose", "strict"])

    @parametrize
    def test_method_create_variation(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            image = client.images.create_variation(
                image=b"Example data",
            )

        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_method_create_variation_with_all_params(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            image = client.images.create_variation(
                image=b"Example data",
                model="gpt-image-1.5",
                n=1,
                response_format="url",
                size="1024x1024",
                user="user-1234",
            )

        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_raw_response_create_variation(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            response = client.images.with_raw_response.create_variation(
                image=b"Example data",
            )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        image = response.parse()
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_streaming_response_create_variation(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            with client.images.with_streaming_response.create_variation(
                image=b"Example data",
            ) as response:
                assert not response.is_closed
                assert response.http_request.headers.get("X-Stainless-Lang") == "python"

                image = response.parse()
                assert_matches_type(ImagesResponse, image, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_edit_overload_1(self, client: OpenAI) -> None:
        image = client.images.edit(
            prompt="Add a watercolor effect to this image",
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        )
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_method_edit_with_all_params_overload_1(self, client: OpenAI) -> None:
        image = client.images.edit(
            prompt="Add a watercolor effect to this image",
            background="transparent",
            complexity="low",
            encrypted_edit_state="encrypted_edit_state",
            frame_count=2,
            frame_duration_ms=20,
            image=b"Example data",
            images=[
                {
                    "file_id": "file-abc123",
                    "image_url": "https://example.com/source-image.png",
                }
            ],
            input_fidelity="high",
            markup=b"Example data",
            mask=b"Example data",
            model="gpt-image-2.6-flare",
            moderation="auto",
            n=1,
            output_compression=100,
            output_format="png",
            partial_images=1,
            previous_request_id="req_123",
            quality="high",
            response_format="url",
            safety_identifier="user-1234",
            size="1024x1024",
            store=True,
            stream=False,
            svg={
                "model": "x",
                "reasoning": {"effort": "none"},
            },
            user="user-1234",
        )
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_raw_response_edit_overload_1(self, client: OpenAI) -> None:
        response = client.images.with_raw_response.edit(
            prompt="Add a watercolor effect to this image",
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        image = response.parse()
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_streaming_response_edit_overload_1(self, client: OpenAI) -> None:
        with client.images.with_streaming_response.edit(
            prompt="Add a watercolor effect to this image",
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            image = response.parse()
            assert_matches_type(ImagesResponse, image, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_edit_overload_2(self, client: OpenAI) -> None:
        image_stream = client.images.edit(
            prompt="Add a watercolor effect to this image",
            stream=True,
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        )
        image_stream.response.close()

    @parametrize
    def test_method_edit_with_all_params_overload_2(self, client: OpenAI) -> None:
        image_stream = client.images.edit(
            prompt="Add a watercolor effect to this image",
            stream=True,
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
            background="transparent",
            complexity="low",
            encrypted_edit_state="encrypted_edit_state",
            frame_count=2,
            frame_duration_ms=20,
            images=[
                {
                    "file_id": "file-abc123",
                    "image_url": "https://example.com/source-image.png",
                }
            ],
            input_fidelity="high",
            markup=b"Example data",
            mask=b"Example data",
            moderation="auto",
            n=1,
            output_compression=100,
            output_format="png",
            partial_images=1,
            response_format="url",
            safety_identifier="user-1234",
            store=True,
            svg={
                "model": "x",
                "reasoning": {"effort": "none"},
            },
            user="user-1234",
        )
        image_stream.response.close()

    @parametrize
    def test_raw_response_edit_overload_2(self, client: OpenAI) -> None:
        response = client.images.with_raw_response.edit(
            prompt="Add a watercolor effect to this image",
            stream=True,
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        )

        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        stream = response.parse()
        assert isinstance(stream, _Stream)
        stream.close()

    @parametrize
    def test_streaming_response_edit_overload_2(self, client: OpenAI) -> None:
        with client.images.with_streaming_response.edit(
            prompt="Add a watercolor effect to this image",
            stream=True,
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            stream = response.parse()
            assert isinstance(stream, _Stream)
            stream.close()

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_generate_overload_1(self, client: OpenAI) -> None:
        image = client.images.generate(
            prompt="A cute baby sea otter",
        )
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_method_generate_with_all_params_overload_1(self, client: OpenAI) -> None:
        image = client.images.generate(
            prompt="A cute baby sea otter",
            background="transparent",
            complexity="low",
            frame_count=2,
            frame_duration_ms=20,
            model="gpt-image-2.6-flare",
            moderation="low",
            n=1,
            output_compression=100,
            output_format="png",
            partial_images=1,
            quality="medium",
            response_format="url",
            safety_identifier="user-1234",
            size="1024x1024",
            stream=False,
            style="vivid",
            svg={
                "model": "x",
                "reasoning": {"effort": "none"},
            },
            user="user-1234",
        )
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_raw_response_generate_overload_1(self, client: OpenAI) -> None:
        response = client.images.with_raw_response.generate(
            prompt="A cute baby sea otter",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        image = response.parse()
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    def test_streaming_response_generate_overload_1(self, client: OpenAI) -> None:
        with client.images.with_streaming_response.generate(
            prompt="A cute baby sea otter",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            image = response.parse()
            assert_matches_type(ImagesResponse, image, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_method_generate_overload_2(self, client: OpenAI) -> None:
        image_stream = client.images.generate(
            prompt="A cute baby sea otter",
            stream=True,
        )
        image_stream.response.close()

    @parametrize
    def test_method_generate_with_all_params_overload_2(self, client: OpenAI) -> None:
        image_stream = client.images.generate(
            prompt="A cute baby sea otter",
            stream=True,
            background="transparent",
            complexity="low",
            frame_count=2,
            frame_duration_ms=20,
            model="gpt-image-2.6-flare",
            moderation="low",
            n=1,
            output_compression=100,
            output_format="png",
            partial_images=1,
            quality="medium",
            response_format="url",
            safety_identifier="user-1234",
            size="1024x1024",
            style="vivid",
            svg={
                "model": "x",
                "reasoning": {"effort": "none"},
            },
            user="user-1234",
        )
        image_stream.response.close()

    @parametrize
    def test_raw_response_generate_overload_2(self, client: OpenAI) -> None:
        response = client.images.with_raw_response.generate(
            prompt="A cute baby sea otter",
            stream=True,
        )

        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        stream = response.parse()
        assert isinstance(stream, _Stream)
        stream.close()

    @parametrize
    def test_streaming_response_generate_overload_2(self, client: OpenAI) -> None:
        with client.images.with_streaming_response.generate(
            prompt="A cute baby sea otter",
            stream=True,
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            stream = response.parse()
            assert isinstance(stream, _Stream)
            stream.close()

        assert cast(Any, response.is_closed) is True


class TestAsyncImages:
    parametrize = pytest.mark.parametrize(
        "async_client", [False, True, {"http_client": "aiohttp"}], indirect=True, ids=["loose", "strict", "aiohttp"]
    )

    @parametrize
    async def test_method_create_variation(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            image = await async_client.images.create_variation(
                image=b"Example data",
            )

        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_method_create_variation_with_all_params(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            image = await async_client.images.create_variation(
                image=b"Example data",
                model="gpt-image-1.5",
                n=1,
                response_format="url",
                size="1024x1024",
                user="user-1234",
            )

        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_raw_response_create_variation(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            response = await async_client.images.with_raw_response.create_variation(
                image=b"Example data",
            )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        image = response.parse()
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_streaming_response_create_variation(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            async with async_client.images.with_streaming_response.create_variation(
                image=b"Example data",
            ) as response:
                assert not response.is_closed
                assert response.http_request.headers.get("X-Stainless-Lang") == "python"

                image = await response.parse()
                assert_matches_type(ImagesResponse, image, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_edit_overload_1(self, async_client: AsyncOpenAI) -> None:
        image = await async_client.images.edit(
            prompt="Add a watercolor effect to this image",
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        )
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_method_edit_with_all_params_overload_1(self, async_client: AsyncOpenAI) -> None:
        image = await async_client.images.edit(
            prompt="Add a watercolor effect to this image",
            background="transparent",
            complexity="low",
            encrypted_edit_state="encrypted_edit_state",
            frame_count=2,
            frame_duration_ms=20,
            image=b"Example data",
            images=[
                {
                    "file_id": "file-abc123",
                    "image_url": "https://example.com/source-image.png",
                }
            ],
            input_fidelity="high",
            markup=b"Example data",
            mask=b"Example data",
            model="gpt-image-2.6-flare",
            moderation="auto",
            n=1,
            output_compression=100,
            output_format="png",
            partial_images=1,
            previous_request_id="req_123",
            quality="high",
            response_format="url",
            safety_identifier="user-1234",
            size="1024x1024",
            store=True,
            stream=False,
            svg={
                "model": "x",
                "reasoning": {"effort": "none"},
            },
            user="user-1234",
        )
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_raw_response_edit_overload_1(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.images.with_raw_response.edit(
            prompt="Add a watercolor effect to this image",
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        image = response.parse()
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_streaming_response_edit_overload_1(self, async_client: AsyncOpenAI) -> None:
        async with async_client.images.with_streaming_response.edit(
            prompt="Add a watercolor effect to this image",
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            image = await response.parse()
            assert_matches_type(ImagesResponse, image, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_edit_overload_2(self, async_client: AsyncOpenAI) -> None:
        image_stream = await async_client.images.edit(
            prompt="Add a watercolor effect to this image",
            stream=True,
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        )
        await image_stream.response.aclose()

    @parametrize
    async def test_method_edit_with_all_params_overload_2(self, async_client: AsyncOpenAI) -> None:
        image_stream = await async_client.images.edit(
            prompt="Add a watercolor effect to this image",
            stream=True,
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
            background="transparent",
            complexity="low",
            encrypted_edit_state="encrypted_edit_state",
            frame_count=2,
            frame_duration_ms=20,
            images=[
                {
                    "file_id": "file-abc123",
                    "image_url": "https://example.com/source-image.png",
                }
            ],
            input_fidelity="high",
            markup=b"Example data",
            mask=b"Example data",
            moderation="auto",
            n=1,
            output_compression=100,
            output_format="png",
            partial_images=1,
            response_format="url",
            safety_identifier="user-1234",
            store=True,
            svg={
                "model": "x",
                "reasoning": {"effort": "none"},
            },
            user="user-1234",
        )
        await image_stream.response.aclose()

    @parametrize
    async def test_raw_response_edit_overload_2(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.images.with_raw_response.edit(
            prompt="Add a watercolor effect to this image",
            stream=True,
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        )

        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        stream = response.parse()
        assert isinstance(stream, _AsyncStream)
        await stream.close()

    @parametrize
    async def test_streaming_response_edit_overload_2(self, async_client: AsyncOpenAI) -> None:
        async with async_client.images.with_streaming_response.edit(
            prompt="Add a watercolor effect to this image",
            stream=True,
            image=b"Example data",
            model="gpt-image-2.6-flare",
            previous_request_id="req_123",
            quality="high",
            size="1024x1024",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            stream = await response.parse()
            assert isinstance(stream, _AsyncStream)
            await stream.close()

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_generate_overload_1(self, async_client: AsyncOpenAI) -> None:
        image = await async_client.images.generate(
            prompt="A cute baby sea otter",
        )
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_method_generate_with_all_params_overload_1(self, async_client: AsyncOpenAI) -> None:
        image = await async_client.images.generate(
            prompt="A cute baby sea otter",
            background="transparent",
            complexity="low",
            frame_count=2,
            frame_duration_ms=20,
            model="gpt-image-2.6-flare",
            moderation="low",
            n=1,
            output_compression=100,
            output_format="png",
            partial_images=1,
            quality="medium",
            response_format="url",
            safety_identifier="user-1234",
            size="1024x1024",
            stream=False,
            style="vivid",
            svg={
                "model": "x",
                "reasoning": {"effort": "none"},
            },
            user="user-1234",
        )
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_raw_response_generate_overload_1(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.images.with_raw_response.generate(
            prompt="A cute baby sea otter",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        image = response.parse()
        assert_matches_type(ImagesResponse, image, path=["response"])

    @parametrize
    async def test_streaming_response_generate_overload_1(self, async_client: AsyncOpenAI) -> None:
        async with async_client.images.with_streaming_response.generate(
            prompt="A cute baby sea otter",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            image = await response.parse()
            assert_matches_type(ImagesResponse, image, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_method_generate_overload_2(self, async_client: AsyncOpenAI) -> None:
        image_stream = await async_client.images.generate(
            prompt="A cute baby sea otter",
            stream=True,
        )
        await image_stream.response.aclose()

    @parametrize
    async def test_method_generate_with_all_params_overload_2(self, async_client: AsyncOpenAI) -> None:
        image_stream = await async_client.images.generate(
            prompt="A cute baby sea otter",
            stream=True,
            background="transparent",
            complexity="low",
            frame_count=2,
            frame_duration_ms=20,
            model="gpt-image-2.6-flare",
            moderation="low",
            n=1,
            output_compression=100,
            output_format="png",
            partial_images=1,
            quality="medium",
            response_format="url",
            safety_identifier="user-1234",
            size="1024x1024",
            style="vivid",
            svg={
                "model": "x",
                "reasoning": {"effort": "none"},
            },
            user="user-1234",
        )
        await image_stream.response.aclose()

    @parametrize
    async def test_raw_response_generate_overload_2(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.images.with_raw_response.generate(
            prompt="A cute baby sea otter",
            stream=True,
        )

        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        stream = response.parse()
        assert isinstance(stream, _AsyncStream)
        await stream.close()

    @parametrize
    async def test_streaming_response_generate_overload_2(self, async_client: AsyncOpenAI) -> None:
        async with async_client.images.with_streaming_response.generate(
            prompt="A cute baby sea otter",
            stream=True,
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            stream = await response.parse()
            assert isinstance(stream, _AsyncStream)
            await stream.close()

        assert cast(Any, response.is_closed) is True
