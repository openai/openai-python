# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import httpx2

from .... import _legacy_response
from ...._types import Body, Query, Headers, NotGiven, not_given
from ...._utils import maybe_transform, async_maybe_transform
from ...._compat import cached_property
from ...._resource import SyncAPIResource, AsyncAPIResource
from ...._response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from ...._base_client import make_request_options
from ....types.admin.organization import api_key_setting_update_params
from ....types.admin.organization.api_key_creation_update_param import APIKeyCreationUpdateParam
from ....types.admin.organization.organization_api_key_settings import OrganizationAPIKeySettings

__all__ = ["APIKeySettings", "AsyncAPIKeySettings"]


class APIKeySettings(SyncAPIResource):
    @cached_property
    def with_raw_response(self) -> APIKeySettingsWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return APIKeySettingsWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> APIKeySettingsWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return APIKeySettingsWithStreamingResponse(self)

    def retrieve(
        self,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> OrganizationAPIKeySettings:
        """Retrieve the organization policy for creating new project-attached keys."""
        return self._get(
            "/organization/api_key_settings",
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=OrganizationAPIKeySettings,
        )

    def update(
        self,
        *,
        creation: APIKeyCreationUpdateParam,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> OrganizationAPIKeySettings:
        """Update which project-attached keys can be created.

        Requires organization.read
        and organization.write. Omitted key types retain their current policy.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        return self._post(
            "/organization/api_key_settings",
            body=maybe_transform({"creation": creation}, api_key_setting_update_params.APIKeySettingUpdateParams),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=OrganizationAPIKeySettings,
        )


class AsyncAPIKeySettings(AsyncAPIResource):
    @cached_property
    def with_raw_response(self) -> AsyncAPIKeySettingsWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncAPIKeySettingsWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncAPIKeySettingsWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncAPIKeySettingsWithStreamingResponse(self)

    async def retrieve(
        self,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> OrganizationAPIKeySettings:
        """Retrieve the organization policy for creating new project-attached keys."""
        return await self._get(
            "/organization/api_key_settings",
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=OrganizationAPIKeySettings,
        )

    async def update(
        self,
        *,
        creation: APIKeyCreationUpdateParam,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> OrganizationAPIKeySettings:
        """Update which project-attached keys can be created.

        Requires organization.read
        and organization.write. Omitted key types retain their current policy.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        return await self._post(
            "/organization/api_key_settings",
            body=await async_maybe_transform(
                {"creation": creation}, api_key_setting_update_params.APIKeySettingUpdateParams
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=OrganizationAPIKeySettings,
        )


class APIKeySettingsWithRawResponse:
    def __init__(self, api_key_settings: APIKeySettings) -> None:
        self._api_key_settings = api_key_settings

        self.retrieve = _legacy_response.to_raw_response_wrapper(
            api_key_settings.retrieve,
        )
        self.update = _legacy_response.to_raw_response_wrapper(
            api_key_settings.update,
        )


class AsyncAPIKeySettingsWithRawResponse:
    def __init__(self, api_key_settings: AsyncAPIKeySettings) -> None:
        self._api_key_settings = api_key_settings

        self.retrieve = _legacy_response.async_to_raw_response_wrapper(
            api_key_settings.retrieve,
        )
        self.update = _legacy_response.async_to_raw_response_wrapper(
            api_key_settings.update,
        )


class APIKeySettingsWithStreamingResponse:
    def __init__(self, api_key_settings: APIKeySettings) -> None:
        self._api_key_settings = api_key_settings

        self.retrieve = to_streamed_response_wrapper(
            api_key_settings.retrieve,
        )
        self.update = to_streamed_response_wrapper(
            api_key_settings.update,
        )


class AsyncAPIKeySettingsWithStreamingResponse:
    def __init__(self, api_key_settings: AsyncAPIKeySettings) -> None:
        self._api_key_settings = api_key_settings

        self.retrieve = async_to_streamed_response_wrapper(
            api_key_settings.retrieve,
        )
        self.update = async_to_streamed_response_wrapper(
            api_key_settings.update,
        )
