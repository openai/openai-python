# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import os
from typing import Any, cast

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.utils import assert_matches_type
from openai.pagination import SyncCursorPage, AsyncCursorPage
from openai.types.beta.agents.memory_stores import (
    MemoryNote,
    MemoryNoteDeleted,
    MemoryNoteMetadata,
)

base_url = os.environ.get("TEST_API_BASE_URL", "http://127.0.0.1:4010")


class TestNotes:
    parametrize = pytest.mark.parametrize("client", [False, True], indirect=True, ids=["loose", "strict"])

    @parametrize
    def test_method_create(self, client: OpenAI) -> None:
        note = client.beta.agents.memory_stores.notes.create(
            store_id="store_id",
            content="content",
            path="path",
        )
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    def test_raw_response_create(self, client: OpenAI) -> None:
        response = client.beta.agents.memory_stores.notes.with_raw_response.create(
            store_id="store_id",
            content="content",
            path="path",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    def test_streaming_response_create(self, client: OpenAI) -> None:
        with client.beta.agents.memory_stores.notes.with_streaming_response.create(
            store_id="store_id",
            content="content",
            path="path",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = response.parse()
            assert_matches_type(MemoryNote, note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_create(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            client.beta.agents.memory_stores.notes.with_raw_response.create(
                store_id="",
                content="content",
                path="path",
            )

    @parametrize
    def test_method_retrieve(self, client: OpenAI) -> None:
        note = client.beta.agents.memory_stores.notes.retrieve(
            note_id="note_id",
            store_id="store_id",
        )
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    def test_raw_response_retrieve(self, client: OpenAI) -> None:
        response = client.beta.agents.memory_stores.notes.with_raw_response.retrieve(
            note_id="note_id",
            store_id="store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    def test_streaming_response_retrieve(self, client: OpenAI) -> None:
        with client.beta.agents.memory_stores.notes.with_streaming_response.retrieve(
            note_id="note_id",
            store_id="store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = response.parse()
            assert_matches_type(MemoryNote, note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_retrieve(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            client.beta.agents.memory_stores.notes.with_raw_response.retrieve(
                note_id="note_id",
                store_id="",
            )

        with pytest.raises(ValueError, match=r"Expected a non-empty value for `note_id` but received ''"):
            client.beta.agents.memory_stores.notes.with_raw_response.retrieve(
                note_id="",
                store_id="store_id",
            )

    @parametrize
    def test_method_update(self, client: OpenAI) -> None:
        note = client.beta.agents.memory_stores.notes.update(
            note_id="note_id",
            store_id="store_id",
            content="content",
            expected_revision=0,
        )
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    def test_raw_response_update(self, client: OpenAI) -> None:
        response = client.beta.agents.memory_stores.notes.with_raw_response.update(
            note_id="note_id",
            store_id="store_id",
            content="content",
            expected_revision=0,
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    def test_streaming_response_update(self, client: OpenAI) -> None:
        with client.beta.agents.memory_stores.notes.with_streaming_response.update(
            note_id="note_id",
            store_id="store_id",
            content="content",
            expected_revision=0,
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = response.parse()
            assert_matches_type(MemoryNote, note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_update(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            client.beta.agents.memory_stores.notes.with_raw_response.update(
                note_id="note_id",
                store_id="",
                content="content",
                expected_revision=0,
            )

        with pytest.raises(ValueError, match=r"Expected a non-empty value for `note_id` but received ''"):
            client.beta.agents.memory_stores.notes.with_raw_response.update(
                note_id="",
                store_id="store_id",
                content="content",
                expected_revision=0,
            )

    @parametrize
    def test_method_list(self, client: OpenAI) -> None:
        note = client.beta.agents.memory_stores.notes.list(
            store_id="store_id",
        )
        assert_matches_type(SyncCursorPage[MemoryNoteMetadata], note, path=["response"])

    @parametrize
    def test_method_list_with_all_params(self, client: OpenAI) -> None:
        note = client.beta.agents.memory_stores.notes.list(
            store_id="store_id",
            after="after",
            limit=1,
        )
        assert_matches_type(SyncCursorPage[MemoryNoteMetadata], note, path=["response"])

    @parametrize
    def test_raw_response_list(self, client: OpenAI) -> None:
        response = client.beta.agents.memory_stores.notes.with_raw_response.list(
            store_id="store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(SyncCursorPage[MemoryNoteMetadata], note, path=["response"])

    @parametrize
    def test_streaming_response_list(self, client: OpenAI) -> None:
        with client.beta.agents.memory_stores.notes.with_streaming_response.list(
            store_id="store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = response.parse()
            assert_matches_type(SyncCursorPage[MemoryNoteMetadata], note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_list(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            client.beta.agents.memory_stores.notes.with_raw_response.list(
                store_id="",
            )

    @parametrize
    def test_method_delete(self, client: OpenAI) -> None:
        note = client.beta.agents.memory_stores.notes.delete(
            note_id="note_id",
            store_id="store_id",
            expected_revision=0,
        )
        assert_matches_type(MemoryNoteDeleted, note, path=["response"])

    @parametrize
    def test_raw_response_delete(self, client: OpenAI) -> None:
        response = client.beta.agents.memory_stores.notes.with_raw_response.delete(
            note_id="note_id",
            store_id="store_id",
            expected_revision=0,
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(MemoryNoteDeleted, note, path=["response"])

    @parametrize
    def test_streaming_response_delete(self, client: OpenAI) -> None:
        with client.beta.agents.memory_stores.notes.with_streaming_response.delete(
            note_id="note_id",
            store_id="store_id",
            expected_revision=0,
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = response.parse()
            assert_matches_type(MemoryNoteDeleted, note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_delete(self, client: OpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            client.beta.agents.memory_stores.notes.with_raw_response.delete(
                note_id="note_id",
                store_id="",
                expected_revision=0,
            )

        with pytest.raises(ValueError, match=r"Expected a non-empty value for `note_id` but received ''"):
            client.beta.agents.memory_stores.notes.with_raw_response.delete(
                note_id="",
                store_id="store_id",
                expected_revision=0,
            )


class TestAsyncNotes:
    parametrize = pytest.mark.parametrize(
        "async_client", [False, True, {"http_client": "aiohttp"}], indirect=True, ids=["loose", "strict", "aiohttp"]
    )

    @parametrize
    async def test_method_create(self, async_client: AsyncOpenAI) -> None:
        note = await async_client.beta.agents.memory_stores.notes.create(
            store_id="store_id",
            content="content",
            path="path",
        )
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    async def test_raw_response_create(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.memory_stores.notes.with_raw_response.create(
            store_id="store_id",
            content="content",
            path="path",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    async def test_streaming_response_create(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.memory_stores.notes.with_streaming_response.create(
            store_id="store_id",
            content="content",
            path="path",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = await response.parse()
            assert_matches_type(MemoryNote, note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_create(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            await async_client.beta.agents.memory_stores.notes.with_raw_response.create(
                store_id="",
                content="content",
                path="path",
            )

    @parametrize
    async def test_method_retrieve(self, async_client: AsyncOpenAI) -> None:
        note = await async_client.beta.agents.memory_stores.notes.retrieve(
            note_id="note_id",
            store_id="store_id",
        )
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    async def test_raw_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.memory_stores.notes.with_raw_response.retrieve(
            note_id="note_id",
            store_id="store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    async def test_streaming_response_retrieve(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.memory_stores.notes.with_streaming_response.retrieve(
            note_id="note_id",
            store_id="store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = await response.parse()
            assert_matches_type(MemoryNote, note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_retrieve(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            await async_client.beta.agents.memory_stores.notes.with_raw_response.retrieve(
                note_id="note_id",
                store_id="",
            )

        with pytest.raises(ValueError, match=r"Expected a non-empty value for `note_id` but received ''"):
            await async_client.beta.agents.memory_stores.notes.with_raw_response.retrieve(
                note_id="",
                store_id="store_id",
            )

    @parametrize
    async def test_method_update(self, async_client: AsyncOpenAI) -> None:
        note = await async_client.beta.agents.memory_stores.notes.update(
            note_id="note_id",
            store_id="store_id",
            content="content",
            expected_revision=0,
        )
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    async def test_raw_response_update(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.memory_stores.notes.with_raw_response.update(
            note_id="note_id",
            store_id="store_id",
            content="content",
            expected_revision=0,
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(MemoryNote, note, path=["response"])

    @parametrize
    async def test_streaming_response_update(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.memory_stores.notes.with_streaming_response.update(
            note_id="note_id",
            store_id="store_id",
            content="content",
            expected_revision=0,
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = await response.parse()
            assert_matches_type(MemoryNote, note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_update(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            await async_client.beta.agents.memory_stores.notes.with_raw_response.update(
                note_id="note_id",
                store_id="",
                content="content",
                expected_revision=0,
            )

        with pytest.raises(ValueError, match=r"Expected a non-empty value for `note_id` but received ''"):
            await async_client.beta.agents.memory_stores.notes.with_raw_response.update(
                note_id="",
                store_id="store_id",
                content="content",
                expected_revision=0,
            )

    @parametrize
    async def test_method_list(self, async_client: AsyncOpenAI) -> None:
        note = await async_client.beta.agents.memory_stores.notes.list(
            store_id="store_id",
        )
        assert_matches_type(AsyncCursorPage[MemoryNoteMetadata], note, path=["response"])

    @parametrize
    async def test_method_list_with_all_params(self, async_client: AsyncOpenAI) -> None:
        note = await async_client.beta.agents.memory_stores.notes.list(
            store_id="store_id",
            after="after",
            limit=1,
        )
        assert_matches_type(AsyncCursorPage[MemoryNoteMetadata], note, path=["response"])

    @parametrize
    async def test_raw_response_list(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.memory_stores.notes.with_raw_response.list(
            store_id="store_id",
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(AsyncCursorPage[MemoryNoteMetadata], note, path=["response"])

    @parametrize
    async def test_streaming_response_list(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.memory_stores.notes.with_streaming_response.list(
            store_id="store_id",
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = await response.parse()
            assert_matches_type(AsyncCursorPage[MemoryNoteMetadata], note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_list(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            await async_client.beta.agents.memory_stores.notes.with_raw_response.list(
                store_id="",
            )

    @parametrize
    async def test_method_delete(self, async_client: AsyncOpenAI) -> None:
        note = await async_client.beta.agents.memory_stores.notes.delete(
            note_id="note_id",
            store_id="store_id",
            expected_revision=0,
        )
        assert_matches_type(MemoryNoteDeleted, note, path=["response"])

    @parametrize
    async def test_raw_response_delete(self, async_client: AsyncOpenAI) -> None:
        response = await async_client.beta.agents.memory_stores.notes.with_raw_response.delete(
            note_id="note_id",
            store_id="store_id",
            expected_revision=0,
        )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        note = response.parse()
        assert_matches_type(MemoryNoteDeleted, note, path=["response"])

    @parametrize
    async def test_streaming_response_delete(self, async_client: AsyncOpenAI) -> None:
        async with async_client.beta.agents.memory_stores.notes.with_streaming_response.delete(
            note_id="note_id",
            store_id="store_id",
            expected_revision=0,
        ) as response:
            assert not response.is_closed
            assert response.http_request.headers.get("X-Stainless-Lang") == "python"

            note = await response.parse()
            assert_matches_type(MemoryNoteDeleted, note, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_delete(self, async_client: AsyncOpenAI) -> None:
        with pytest.raises(ValueError, match=r"Expected a non-empty value for `store_id` but received ''"):
            await async_client.beta.agents.memory_stores.notes.with_raw_response.delete(
                note_id="note_id",
                store_id="",
                expected_revision=0,
            )

        with pytest.raises(ValueError, match=r"Expected a non-empty value for `note_id` but received ''"):
            await async_client.beta.agents.memory_stores.notes.with_raw_response.delete(
                note_id="",
                store_id="store_id",
                expected_revision=0,
            )
