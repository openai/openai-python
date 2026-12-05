# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional

import httpx2

from ..... import _legacy_response
from ....._types import Body, Omit, Query, Headers, NotGiven, omit, not_given
from ....._utils import path_template, maybe_transform, async_maybe_transform
from ....._compat import cached_property
from ....._resource import SyncAPIResource, AsyncAPIResource
from ....._response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from .....pagination import SyncCursorPage, AsyncCursorPage
from ....._base_client import AsyncPaginator, make_request_options
from .....types.beta.agents.memory_stores import (
    note_list_params,
    note_create_params,
    note_delete_params,
    note_update_params,
)
from .....types.beta.agents.memory_stores.memory_note import MemoryNote
from .....types.beta.agents.memory_stores.memory_note_deleted import MemoryNoteDeleted
from .....types.beta.agents.memory_stores.memory_note_metadata import MemoryNoteMetadata

__all__ = ["Notes", "AsyncNotes"]


class Notes(SyncAPIResource):
    @cached_property
    def with_raw_response(self) -> NotesWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return NotesWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> NotesWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return NotesWithStreamingResponse(self)

    def create(
        self,
        store_id: str,
        *,
        content: str,
        path: str,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryNote:
        """
        Create a memory note.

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
            path_template("/agents/memory_stores/{store_id}/notes", store_id=store_id),
            body=maybe_transform(
                {
                    "content": content,
                    "path": path,
                },
                note_create_params.NoteCreateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryNote,
        )

    def retrieve(
        self,
        note_id: str,
        *,
        store_id: str,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryNote:
        """
        Retrieve a memory note.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        if not note_id:
            raise ValueError(f"Expected a non-empty value for `note_id` but received {note_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get(
            path_template("/agents/memory_stores/{store_id}/notes/{note_id}", store_id=store_id, note_id=note_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryNote,
        )

    def update(
        self,
        note_id: str,
        *,
        store_id: str,
        content: str,
        expected_revision: int,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryNote:
        """
        Update a memory note.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        if not note_id:
            raise ValueError(f"Expected a non-empty value for `note_id` but received {note_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._post(
            path_template("/agents/memory_stores/{store_id}/notes/{note_id}", store_id=store_id, note_id=note_id),
            body=maybe_transform(
                {
                    "content": content,
                    "expected_revision": expected_revision,
                },
                note_update_params.NoteUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryNote,
        )

    def list(
        self,
        store_id: str,
        *,
        after: Optional[str] | Omit = omit,
        limit: Optional[int] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> SyncCursorPage[MemoryNoteMetadata]:
        """
        List memory notes.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get_api_list(
            path_template("/agents/memory_stores/{store_id}/notes", store_id=store_id),
            page=SyncCursorPage[MemoryNoteMetadata],
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "after": after,
                        "limit": limit,
                    },
                    note_list_params.NoteListParams,
                ),
                security={"bearer_auth": True},
            ),
            model=MemoryNoteMetadata,
        )

    def delete(
        self,
        note_id: str,
        *,
        store_id: str,
        expected_revision: int,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryNoteDeleted:
        """
        Delete a memory note.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        if not note_id:
            raise ValueError(f"Expected a non-empty value for `note_id` but received {note_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._delete(
            path_template("/agents/memory_stores/{store_id}/notes/{note_id}", store_id=store_id, note_id=note_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform({"expected_revision": expected_revision}, note_delete_params.NoteDeleteParams),
                security={"bearer_auth": True},
            ),
            cast_to=MemoryNoteDeleted,
        )


class AsyncNotes(AsyncAPIResource):
    @cached_property
    def with_raw_response(self) -> AsyncNotesWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncNotesWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncNotesWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncNotesWithStreamingResponse(self)

    async def create(
        self,
        store_id: str,
        *,
        content: str,
        path: str,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryNote:
        """
        Create a memory note.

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
            path_template("/agents/memory_stores/{store_id}/notes", store_id=store_id),
            body=await async_maybe_transform(
                {
                    "content": content,
                    "path": path,
                },
                note_create_params.NoteCreateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryNote,
        )

    async def retrieve(
        self,
        note_id: str,
        *,
        store_id: str,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryNote:
        """
        Retrieve a memory note.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        if not note_id:
            raise ValueError(f"Expected a non-empty value for `note_id` but received {note_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._get(
            path_template("/agents/memory_stores/{store_id}/notes/{note_id}", store_id=store_id, note_id=note_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryNote,
        )

    async def update(
        self,
        note_id: str,
        *,
        store_id: str,
        content: str,
        expected_revision: int,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryNote:
        """
        Update a memory note.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        if not note_id:
            raise ValueError(f"Expected a non-empty value for `note_id` but received {note_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._post(
            path_template("/agents/memory_stores/{store_id}/notes/{note_id}", store_id=store_id, note_id=note_id),
            body=await async_maybe_transform(
                {
                    "content": content,
                    "expected_revision": expected_revision,
                },
                note_update_params.NoteUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=MemoryNote,
        )

    def list(
        self,
        store_id: str,
        *,
        after: Optional[str] | Omit = omit,
        limit: Optional[int] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AsyncPaginator[MemoryNoteMetadata, AsyncCursorPage[MemoryNoteMetadata]]:
        """
        List memory notes.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get_api_list(
            path_template("/agents/memory_stores/{store_id}/notes", store_id=store_id),
            page=AsyncCursorPage[MemoryNoteMetadata],
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "after": after,
                        "limit": limit,
                    },
                    note_list_params.NoteListParams,
                ),
                security={"bearer_auth": True},
            ),
            model=MemoryNoteMetadata,
        )

    async def delete(
        self,
        note_id: str,
        *,
        store_id: str,
        expected_revision: int,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> MemoryNoteDeleted:
        """
        Delete a memory note.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not store_id:
            raise ValueError(f"Expected a non-empty value for `store_id` but received {store_id!r}")
        if not note_id:
            raise ValueError(f"Expected a non-empty value for `note_id` but received {note_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._delete(
            path_template("/agents/memory_stores/{store_id}/notes/{note_id}", store_id=store_id, note_id=note_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=await async_maybe_transform(
                    {"expected_revision": expected_revision}, note_delete_params.NoteDeleteParams
                ),
                security={"bearer_auth": True},
            ),
            cast_to=MemoryNoteDeleted,
        )


class NotesWithRawResponse:
    def __init__(self, notes: Notes) -> None:
        self._notes = notes

        self.create = _legacy_response.to_raw_response_wrapper(
            notes.create,
        )
        self.retrieve = _legacy_response.to_raw_response_wrapper(
            notes.retrieve,
        )
        self.update = _legacy_response.to_raw_response_wrapper(
            notes.update,
        )
        self.list = _legacy_response.to_raw_response_wrapper(
            notes.list,
        )
        self.delete = _legacy_response.to_raw_response_wrapper(
            notes.delete,
        )


class AsyncNotesWithRawResponse:
    def __init__(self, notes: AsyncNotes) -> None:
        self._notes = notes

        self.create = _legacy_response.async_to_raw_response_wrapper(
            notes.create,
        )
        self.retrieve = _legacy_response.async_to_raw_response_wrapper(
            notes.retrieve,
        )
        self.update = _legacy_response.async_to_raw_response_wrapper(
            notes.update,
        )
        self.list = _legacy_response.async_to_raw_response_wrapper(
            notes.list,
        )
        self.delete = _legacy_response.async_to_raw_response_wrapper(
            notes.delete,
        )


class NotesWithStreamingResponse:
    def __init__(self, notes: Notes) -> None:
        self._notes = notes

        self.create = to_streamed_response_wrapper(
            notes.create,
        )
        self.retrieve = to_streamed_response_wrapper(
            notes.retrieve,
        )
        self.update = to_streamed_response_wrapper(
            notes.update,
        )
        self.list = to_streamed_response_wrapper(
            notes.list,
        )
        self.delete = to_streamed_response_wrapper(
            notes.delete,
        )


class AsyncNotesWithStreamingResponse:
    def __init__(self, notes: AsyncNotes) -> None:
        self._notes = notes

        self.create = async_to_streamed_response_wrapper(
            notes.create,
        )
        self.retrieve = async_to_streamed_response_wrapper(
            notes.retrieve,
        )
        self.update = async_to_streamed_response_wrapper(
            notes.update,
        )
        self.list = async_to_streamed_response_wrapper(
            notes.list,
        )
        self.delete = async_to_streamed_response_wrapper(
            notes.delete,
        )
