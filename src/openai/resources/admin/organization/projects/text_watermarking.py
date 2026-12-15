# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal

import httpx2

from ..... import _legacy_response
from ....._types import Body, Omit, Query, Headers, NotGiven, SequenceNotStr, omit, not_given
from ....._utils import path_template, maybe_transform, async_maybe_transform
from ....._compat import cached_property
from ....._resource import SyncAPIResource, AsyncAPIResource
from ....._response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from ....._base_client import make_request_options
from .....types.admin.organization.projects import text_watermarking_update_params
from .....types.admin.organization.projects.project_text_watermarking import ProjectTextWatermarking

__all__ = ["TextWatermarking", "AsyncTextWatermarking"]


class TextWatermarking(SyncAPIResource):
    @cached_property
    def with_raw_response(self) -> TextWatermarkingWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return TextWatermarkingWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> TextWatermarkingWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return TextWatermarkingWithStreamingResponse(self)

    def retrieve(
        self,
        project_id: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> ProjectTextWatermarking:
        """Get a project's effective text watermarking model selection.

        If the project
        cannot see all selected fine-tuned models, the read fails with HTTP 409 and
        `error.code` set to `text_watermarking_selection_incomplete`. Restore access to
        read the full list. The saved selection stays intact. Available only to
        organizations enabled for text watermarking. Otherwise, returns HTTP 403 with
        code text_watermarking_unavailable, even with a valid Admin API key.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return self._get(
            path_template("/organization/projects/{project_id}/text_watermarking", project_id=project_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=ProjectTextWatermarking,
        )

    def update(
        self,
        project_id: str,
        *,
        enabled_model_ids: SequenceNotStr[str] | Omit = omit,
        source: Literal["organization_default", "project_override"] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> ProjectTextWatermarking:
        """
        Replace a project's text watermarking selection or restore the organization
        default. The bare model ID covers every `service_tier` except `ultrafast`,
        including `default`, `flex`, `fast`, and `priority`. For `auto`, the resolved
        tier determines the selection. To enable both regular and ultrafast requests
        where supported, send
        `{"enabled_model_ids": ["gpt-5.6-sol", "gpt-5.6-sol (ultrafast)"]}`. Use the
        suffix only in watermarking settings. Keep the bare model ID in generation
        requests. An empty object reads the current settings without changing them. If
        the project cannot see all selected fine-tuned models, the read fails with HTTP
        409 and `error.code` set to `text_watermarking_selection_incomplete`. Restore
        access to read the full list. The saved selection stays intact. A concurrent
        write can also return HTTP 409 with a null error code. In that case, read the
        latest settings and retry. Available only to organizations enabled for text
        watermarking. Otherwise, returns HTTP 403 with code
        text_watermarking_unavailable, even with a valid Admin API key.

        Args:
          enabled_model_ids: Replace the selected model IDs. An empty list disables watermarking. Accepts at
              most 100 distinct model IDs; duplicates are ignored.

          source: Use organization_default to restore inheritance without enabled_model_ids. Use
              project_override with enabled_model_ids to create an override. A model list
              without source also creates an override.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return self._post(
            path_template("/organization/projects/{project_id}/text_watermarking", project_id=project_id),
            body=maybe_transform(
                {
                    "enabled_model_ids": enabled_model_ids,
                    "source": source,
                },
                text_watermarking_update_params.TextWatermarkingUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=ProjectTextWatermarking,
        )


class AsyncTextWatermarking(AsyncAPIResource):
    @cached_property
    def with_raw_response(self) -> AsyncTextWatermarkingWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncTextWatermarkingWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncTextWatermarkingWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncTextWatermarkingWithStreamingResponse(self)

    async def retrieve(
        self,
        project_id: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> ProjectTextWatermarking:
        """Get a project's effective text watermarking model selection.

        If the project
        cannot see all selected fine-tuned models, the read fails with HTTP 409 and
        `error.code` set to `text_watermarking_selection_incomplete`. Restore access to
        read the full list. The saved selection stays intact. Available only to
        organizations enabled for text watermarking. Otherwise, returns HTTP 403 with
        code text_watermarking_unavailable, even with a valid Admin API key.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return await self._get(
            path_template("/organization/projects/{project_id}/text_watermarking", project_id=project_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=ProjectTextWatermarking,
        )

    async def update(
        self,
        project_id: str,
        *,
        enabled_model_ids: SequenceNotStr[str] | Omit = omit,
        source: Literal["organization_default", "project_override"] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> ProjectTextWatermarking:
        """
        Replace a project's text watermarking selection or restore the organization
        default. The bare model ID covers every `service_tier` except `ultrafast`,
        including `default`, `flex`, `fast`, and `priority`. For `auto`, the resolved
        tier determines the selection. To enable both regular and ultrafast requests
        where supported, send
        `{"enabled_model_ids": ["gpt-5.6-sol", "gpt-5.6-sol (ultrafast)"]}`. Use the
        suffix only in watermarking settings. Keep the bare model ID in generation
        requests. An empty object reads the current settings without changing them. If
        the project cannot see all selected fine-tuned models, the read fails with HTTP
        409 and `error.code` set to `text_watermarking_selection_incomplete`. Restore
        access to read the full list. The saved selection stays intact. A concurrent
        write can also return HTTP 409 with a null error code. In that case, read the
        latest settings and retry. Available only to organizations enabled for text
        watermarking. Otherwise, returns HTTP 403 with code
        text_watermarking_unavailable, even with a valid Admin API key.

        Args:
          enabled_model_ids: Replace the selected model IDs. An empty list disables watermarking. Accepts at
              most 100 distinct model IDs; duplicates are ignored.

          source: Use organization_default to restore inheritance without enabled_model_ids. Use
              project_override with enabled_model_ids to create an override. A model list
              without source also creates an override.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return await self._post(
            path_template("/organization/projects/{project_id}/text_watermarking", project_id=project_id),
            body=await async_maybe_transform(
                {
                    "enabled_model_ids": enabled_model_ids,
                    "source": source,
                },
                text_watermarking_update_params.TextWatermarkingUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=ProjectTextWatermarking,
        )


class TextWatermarkingWithRawResponse:
    def __init__(self, text_watermarking: TextWatermarking) -> None:
        self._text_watermarking = text_watermarking

        self.retrieve = _legacy_response.to_raw_response_wrapper(
            text_watermarking.retrieve,
        )
        self.update = _legacy_response.to_raw_response_wrapper(
            text_watermarking.update,
        )


class AsyncTextWatermarkingWithRawResponse:
    def __init__(self, text_watermarking: AsyncTextWatermarking) -> None:
        self._text_watermarking = text_watermarking

        self.retrieve = _legacy_response.async_to_raw_response_wrapper(
            text_watermarking.retrieve,
        )
        self.update = _legacy_response.async_to_raw_response_wrapper(
            text_watermarking.update,
        )


class TextWatermarkingWithStreamingResponse:
    def __init__(self, text_watermarking: TextWatermarking) -> None:
        self._text_watermarking = text_watermarking

        self.retrieve = to_streamed_response_wrapper(
            text_watermarking.retrieve,
        )
        self.update = to_streamed_response_wrapper(
            text_watermarking.update,
        )


class AsyncTextWatermarkingWithStreamingResponse:
    def __init__(self, text_watermarking: AsyncTextWatermarking) -> None:
        self._text_watermarking = text_watermarking

        self.retrieve = async_to_streamed_response_wrapper(
            text_watermarking.retrieve,
        )
        self.update = async_to_streamed_response_wrapper(
            text_watermarking.update,
        )
