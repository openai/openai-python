# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import httpx2

from .... import _legacy_response
from ...._types import Body, Omit, Query, Headers, NotGiven, SequenceNotStr, omit, not_given
from ...._utils import maybe_transform, async_maybe_transform
from ...._compat import cached_property
from ...._resource import SyncAPIResource, AsyncAPIResource
from ...._response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from ...._base_client import make_request_options
from ....types.admin.organization import text_watermarking_update_params
from ....types.admin.organization.organization_text_watermarking import OrganizationTextWatermarking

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
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> OrganizationTextWatermarking:
        """Get the organization's default text watermarking model selection.

        Available only
        to organizations enabled for text watermarking. Otherwise, returns HTTP 403 with
        code text_watermarking_unavailable, even with a valid Admin API key.
        """
        return self._get(
            "/organization/text_watermarking",
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=OrganizationTextWatermarking,
        )

    def update(
        self,
        *,
        enabled_model_ids: SequenceNotStr[str] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> OrganizationTextWatermarking:
        """Replace the organization's default text watermarking model selection.

        The bare
        model ID covers every `service_tier` except `ultrafast`, including `default`,
        `flex`, `fast`, and `priority`. For `auto`, the resolved tier determines the
        selection. To enable both regular and ultrafast requests where supported, send
        `{"enabled_model_ids": ["gpt-6.2-sol", "gpt-6.2-sol (ultrafast)"]}`. Use the
        suffix only in watermarking settings. Keep the bare model ID in generation
        requests. Available only to organizations enabled for text watermarking.
        Otherwise, returns HTTP 403 with code text_watermarking_unavailable, even with a
        valid Admin API key.

        Args:
          enabled_model_ids: Replace the selected model IDs. An empty list disables watermarking. Accepts at
              most 100 distinct model IDs; duplicates are ignored.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        return self._post(
            "/organization/text_watermarking",
            body=maybe_transform(
                {"enabled_model_ids": enabled_model_ids}, text_watermarking_update_params.TextWatermarkingUpdateParams
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=OrganizationTextWatermarking,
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
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> OrganizationTextWatermarking:
        """Get the organization's default text watermarking model selection.

        Available only
        to organizations enabled for text watermarking. Otherwise, returns HTTP 403 with
        code text_watermarking_unavailable, even with a valid Admin API key.
        """
        return await self._get(
            "/organization/text_watermarking",
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=OrganizationTextWatermarking,
        )

    async def update(
        self,
        *,
        enabled_model_ids: SequenceNotStr[str] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> OrganizationTextWatermarking:
        """Replace the organization's default text watermarking model selection.

        The bare
        model ID covers every `service_tier` except `ultrafast`, including `default`,
        `flex`, `fast`, and `priority`. For `auto`, the resolved tier determines the
        selection. To enable both regular and ultrafast requests where supported, send
        `{"enabled_model_ids": ["gpt-6.2-sol", "gpt-6.2-sol (ultrafast)"]}`. Use the
        suffix only in watermarking settings. Keep the bare model ID in generation
        requests. Available only to organizations enabled for text watermarking.
        Otherwise, returns HTTP 403 with code text_watermarking_unavailable, even with a
        valid Admin API key.

        Args:
          enabled_model_ids: Replace the selected model IDs. An empty list disables watermarking. Accepts at
              most 100 distinct model IDs; duplicates are ignored.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        return await self._post(
            "/organization/text_watermarking",
            body=await async_maybe_transform(
                {"enabled_model_ids": enabled_model_ids}, text_watermarking_update_params.TextWatermarkingUpdateParams
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=OrganizationTextWatermarking,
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
