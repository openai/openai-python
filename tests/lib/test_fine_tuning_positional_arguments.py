from __future__ import annotations

from typing import Any, cast

import pytest

from openai import OpenAI, AsyncOpenAI
from tests.utils import assert_matches_type
from openai.pagination import SyncCursorPage, AsyncCursorPage
from openai.types.fine_tuning import FineTuningJobEvent
from openai.types.fine_tuning.jobs import FineTuningJobCheckpoint


class TestCheckpoints:
    parametrize = pytest.mark.parametrize("client", [False, True], indirect=True, ids=["loose", "strict"])

    @parametrize
    def test_method_list(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            checkpoint = client.fine_tuning.jobs.checkpoints.list(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            )
        assert_matches_type(SyncCursorPage[FineTuningJobCheckpoint], checkpoint, path=["response"])

    @parametrize
    def test_method_list_with_all_params(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            checkpoint = client.fine_tuning.jobs.checkpoints.list(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
                after="string",
                limit=0,
            )
        assert_matches_type(SyncCursorPage[FineTuningJobCheckpoint], checkpoint, path=["response"])

    @parametrize
    def test_raw_response_list(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            response = client.fine_tuning.jobs.checkpoints.with_raw_response.list(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        checkpoint = response.parse()
        assert_matches_type(SyncCursorPage[FineTuningJobCheckpoint], checkpoint, path=["response"])

    @parametrize
    def test_streaming_response_list(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            with client.fine_tuning.jobs.checkpoints.with_streaming_response.list(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            ) as response:
                assert not response.is_closed
                assert response.http_request.headers.get("X-Stainless-Lang") == "python"

                checkpoint = response.parse()
                assert_matches_type(SyncCursorPage[FineTuningJobCheckpoint], checkpoint, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_list(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            with pytest.raises(
                ValueError, match=r"Expected a non-empty value for `fine_tuning_job_id` but received ''"
            ):
                client.fine_tuning.jobs.checkpoints.with_raw_response.list(
                    "",
                )


class TestAsyncCheckpoints:
    parametrize = pytest.mark.parametrize(
        "async_client", [False, True, {"http_client": "aiohttp"}], indirect=True, ids=["loose", "strict", "aiohttp"]
    )

    @parametrize
    async def test_method_list(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            checkpoint = await async_client.fine_tuning.jobs.checkpoints.list(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            )
        assert_matches_type(AsyncCursorPage[FineTuningJobCheckpoint], checkpoint, path=["response"])

    @parametrize
    async def test_method_list_with_all_params(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            checkpoint = await async_client.fine_tuning.jobs.checkpoints.list(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
                after="string",
                limit=0,
            )
        assert_matches_type(AsyncCursorPage[FineTuningJobCheckpoint], checkpoint, path=["response"])

    @parametrize
    async def test_raw_response_list(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            response = await async_client.fine_tuning.jobs.checkpoints.with_raw_response.list(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        checkpoint = response.parse()
        assert_matches_type(AsyncCursorPage[FineTuningJobCheckpoint], checkpoint, path=["response"])

    @parametrize
    async def test_streaming_response_list(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            async with async_client.fine_tuning.jobs.checkpoints.with_streaming_response.list(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            ) as response:
                assert not response.is_closed
                assert response.http_request.headers.get("X-Stainless-Lang") == "python"

                checkpoint = await response.parse()
                assert_matches_type(AsyncCursorPage[FineTuningJobCheckpoint], checkpoint, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_list(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            with pytest.raises(
                ValueError, match=r"Expected a non-empty value for `fine_tuning_job_id` but received ''"
            ):
                await async_client.fine_tuning.jobs.checkpoints.with_raw_response.list(
                    "",
                )


class TestJobs:
    parametrize = pytest.mark.parametrize("client", [False, True], indirect=True, ids=["loose", "strict"])

    @parametrize
    def test_method_list_events(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            job = client.fine_tuning.jobs.list_events(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            )
        assert_matches_type(SyncCursorPage[FineTuningJobEvent], job, path=["response"])

    @parametrize
    def test_method_list_events_with_all_params(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            job = client.fine_tuning.jobs.list_events(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
                after="string",
                limit=0,
            )
        assert_matches_type(SyncCursorPage[FineTuningJobEvent], job, path=["response"])

    @parametrize
    def test_raw_response_list_events(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            response = client.fine_tuning.jobs.with_raw_response.list_events(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        job = response.parse()
        assert_matches_type(SyncCursorPage[FineTuningJobEvent], job, path=["response"])

    @parametrize
    def test_streaming_response_list_events(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            with client.fine_tuning.jobs.with_streaming_response.list_events(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            ) as response:
                assert not response.is_closed
                assert response.http_request.headers.get("X-Stainless-Lang") == "python"

                job = response.parse()
                assert_matches_type(SyncCursorPage[FineTuningJobEvent], job, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    def test_path_params_list_events(self, client: OpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            with pytest.raises(
                ValueError, match=r"Expected a non-empty value for `fine_tuning_job_id` but received ''"
            ):
                client.fine_tuning.jobs.with_raw_response.list_events(
                    "",
                )


class TestAsyncJobs:
    parametrize = pytest.mark.parametrize(
        "async_client", [False, True, {"http_client": "aiohttp"}], indirect=True, ids=["loose", "strict", "aiohttp"]
    )

    @parametrize
    async def test_method_list_events(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            job = await async_client.fine_tuning.jobs.list_events(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            )
        assert_matches_type(AsyncCursorPage[FineTuningJobEvent], job, path=["response"])

    @parametrize
    async def test_method_list_events_with_all_params(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            job = await async_client.fine_tuning.jobs.list_events(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
                after="string",
                limit=0,
            )
        assert_matches_type(AsyncCursorPage[FineTuningJobEvent], job, path=["response"])

    @parametrize
    async def test_raw_response_list_events(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            response = await async_client.fine_tuning.jobs.with_raw_response.list_events(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            )

        assert response.is_closed is True
        assert response.http_request.headers.get("X-Stainless-Lang") == "python"
        job = response.parse()
        assert_matches_type(AsyncCursorPage[FineTuningJobEvent], job, path=["response"])

    @parametrize
    async def test_streaming_response_list_events(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            async with async_client.fine_tuning.jobs.with_streaming_response.list_events(
                "ft-AF1WoRqd3aJAHsqc9NY7iL8F",
            ) as response:
                assert not response.is_closed
                assert response.http_request.headers.get("X-Stainless-Lang") == "python"

                job = await response.parse()
                assert_matches_type(AsyncCursorPage[FineTuningJobEvent], job, path=["response"])

        assert cast(Any, response.is_closed) is True

    @parametrize
    async def test_path_params_list_events(self, async_client: AsyncOpenAI) -> None:
        with pytest.warns(DeprecationWarning):
            with pytest.raises(
                ValueError, match=r"Expected a non-empty value for `fine_tuning_job_id` but received ''"
            ):
                await async_client.fine_tuning.jobs.with_raw_response.list_events(
                    "",
                )
