# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Dict, Optional

import httpx2

from ..... import _legacy_response
from .notes import (
    Notes,
    AsyncNotes,
    NotesWithRawResponse,
    AsyncNotesWithRawResponse,
    NotesWithStreamingResponse,
    AsyncNotesWithStreamingResponse,
)
from ....._types import Body, Omit, Query, Headers, NotGiven, omit, not_given
from ....._utils import path_template, maybe_transform, async_maybe_transform
from ....._compat import cached_property
from ....._resource import SyncAPIResource, AsyncAPIResource
from ....._response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from .....pagination import SyncTokenPage, AsyncTokenPage
from ....._base_client import AsyncPaginator, make_request_options
from .....types.beta.agents import memory_store_list_params, memory_store_create_params, memory_store_update_params
from .....types.beta.agents.memory_store import MemoryStore

__all__ = ["MemoryStores", "AsyncMemoryStores"]


class MemoryStores(SyncAPIResource):
    @cached_property
    def notes(self) -> Notes:
        return Notes(self._client)

    @cached_property
    def with_raw_response(self) -> MemoryStoresWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return MemoryStoresWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> MemoryStoresWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return MemoryStoresWithStreamingResponse(self)

    def create(
        self,
        *,
        metadata: Dict[str, str] | Omit = omit,
        name: str | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryStore:
        """
        Create a memory store.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._post(
            "/agents/memory_stores",
            body=maybe_transform(
                {
                    "metadata": metadata,
                    "name": name,
                },
                memory_store_create_params.MemoryStoreCreateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryStore,
        )

    def retrieve(
        self,
        store_id: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryStore:
        """
        Retrieve a memory store.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get(
            path_template("/agents/memory_stores/{store_id}", store_id=store_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryStore,
        )

    def update(
        self,
        store_id: str,
        *,
        metadata: Dict[str, str] | Omit = omit,
        name: str | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryStore:
        """
        Update a memory store.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._post(
            path_template("/agents/memory_stores/{store_id}", store_id=store_id),
            body=maybe_transform(
                {
                    "metadata": metadata,
                    "name": name,
                },
                memory_store_update_params.MemoryStoreUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryStore,
        )

    def list(
        self,
        *,
        limit: Optional[int] | Omit = omit,
        page: Optional[str] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> SyncTokenPage[MemoryStore]:
        """
        List memory stores.

        Args:
          page: Pass the next cursor from the previous page, even if that page was empty.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get_api_list(
            "/agents/memory_stores",
            page=SyncTokenPage[MemoryStore],
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "limit": limit,
                        "page": page,
                    },
                    memory_store_list_params.MemoryStoreListParams,
                ),
                security={"bearer_auth": True},
            ),
            model=MemoryStore,
        )


class AsyncMemoryStores(AsyncAPIResource):
    @cached_property
    def notes(self) -> AsyncNotes:
        return AsyncNotes(self._client)

    @cached_property
    def with_raw_response(self) -> AsyncMemoryStoresWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncMemoryStoresWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncMemoryStoresWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncMemoryStoresWithStreamingResponse(self)

    async def create(
        self,
        *,
        metadata: Dict[str, str] | Omit = omit,
        name: str | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryStore:
        """
        Create a memory store.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._post(
            "/agents/memory_stores",
            body=await async_maybe_transform(
                {
                    "metadata": metadata,
                    "name": name,
                },
                memory_store_create_params.MemoryStoreCreateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryStore,
        )

    async def retrieve(
        self,
        store_id: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryStore:
        """
        Retrieve a memory store.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._get(
            path_template("/agents/memory_stores/{store_id}", store_id=store_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryStore,
        )

    async def update(
        self,
        store_id: str,
        *,
        metadata: Dict[str, str] | Omit = omit,
        name: str | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryStore:
        """
        Update a memory store.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._post(
            path_template("/agents/memory_stores/{store_id}", store_id=store_id),
            body=await async_maybe_transform(
                {
                    "metadata": metadata,
                    "name": name,
                },
                memory_store_update_params.MemoryStoreUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryStore,
        )

    def list(
        self,
        *,
        limit: Optional[int] | Omit = omit,
        page: Optional[str] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AsyncPaginator[MemoryStore, AsyncTokenPage[MemoryStore]]:
        """
        List memory stores.

        Args:
          page: Pass the next cursor from the previous page, even if that page was empty.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get_api_list(
            "/agents/memory_stores",
            page=AsyncTokenPage[MemoryStore],
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "limit": limit,
                        "page": page,
                    },
                    memory_store_list_params.MemoryStoreListParams,
                ),
                security={"bearer_auth": True},
            ),
            model=MemoryStore,
        )


class MemoryStoresWithRawResponse:
    def __init__(self, memory_stores: MemoryStores) -> None:
        self._memory_stores = memory_stores

        self.create = _legacy_response.to_raw_response_wrapper(
            memory_stores.create,
        )
        self.retrieve = _legacy_response.to_raw_response_wrapper(
            memory_stores.retrieve,
        )
        self.update = _legacy_response.to_raw_response_wrapper(
            memory_stores.update,
        )
        self.list = _legacy_response.to_raw_response_wrapper(
            memory_stores.list,
        )

    @cached_property
    def notes(self) -> NotesWithRawResponse:
        return NotesWithRawResponse(self._memory_stores.notes)


class AsyncMemoryStoresWithRawResponse:
    def __init__(self, memory_stores: AsyncMemoryStores) -> None:
        self._memory_stores = memory_stores

        self.create = _legacy_response.async_to_raw_response_wrapper(
            memory_stores.create,
        )
        self.retrieve = _legacy_response.async_to_raw_response_wrapper(
            memory_stores.retrieve,
        )
        self.update = _legacy_response.async_to_raw_response_wrapper(
            memory_stores.update,
        )
        self.list = _legacy_response.async_to_raw_response_wrapper(
            memory_stores.list,
        )

    @cached_property
    def notes(self) -> AsyncNotesWithRawResponse:
        return AsyncNotesWithRawResponse(self._memory_stores.notes)


class MemoryStoresWithStreamingResponse:
    def __init__(self, memory_stores: MemoryStores) -> None:
        self._memory_stores = memory_stores

        self.create = to_streamed_response_wrapper(
            memory_stores.create,
        )
        self.retrieve = to_streamed_response_wrapper(
            memory_stores.retrieve,
        )
        self.update = to_streamed_response_wrapper(
            memory_stores.update,
        )
        self.list = to_streamed_response_wrapper(
            memory_stores.list,
        )

    @cached_property
    def notes(self) -> NotesWithStreamingResponse:
        return NotesWithStreamingResponse(self._memory_stores.notes)


class AsyncMemoryStoresWithStreamingResponse:
    def __init__(self, memory_stores: AsyncMemoryStores) -> None:
        self._memory_stores = memory_stores

        self.create = async_to_streamed_response_wrapper(
            memory_stores.create,
        )
        self.retrieve = async_to_streamed_response_wrapper(
            memory_stores.retrieve,
        )
        self.update = async_to_streamed_response_wrapper(
            memory_stores.update,
        )
        self.list = async_to_streamed_response_wrapper(
            memory_stores.list,
        )

    @cached_property
    def notes(self) -> AsyncNotesWithStreamingResponse:
        return AsyncNotesWithStreamingResponse(self._memory_stores.notes)
