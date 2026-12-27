# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

import httpx2

from ..... import _legacy_response
from ....._types import Body, Query, Headers, NotGiven, not_given
from ....._utils import path_template
from ....._compat import cached_property
from ....._resource import SyncAPIResource, AsyncAPIResource
from ....._response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from ....._base_client import make_request_options
from .....types.admin.organization.projects.project_api_key_expiry_policy import ProjectAPIKeyExpiryPolicy

__all__ = ["APIKeyExpiryPolicy", "AsyncAPIKeyExpiryPolicy"]


class APIKeyExpiryPolicy(SyncAPIResource):
    @cached_property
    def with_raw_response(self) -> APIKeyExpiryPolicyWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return APIKeyExpiryPolicyWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> APIKeyExpiryPolicyWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return APIKeyExpiryPolicyWithStreamingResponse(self)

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
    ) -> ProjectAPIKeyExpiryPolicy:
        """Retrieve the project's saved API key expiry limit and the effective limit.

        The
        shorter limit applies. If only one limit is set, it applies. When the limits are
        equal, `effective_max_expiry_seconds.source` is `project`. If
        `effective_max_expiry_seconds` is null, expiration is optional.

        Args:
          project_id: The ID of the project

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return self._get(
            path_template("/organization/projects/{project_id}/api_key_expiry_policy", project_id=project_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=ProjectAPIKeyExpiryPolicy,
        )


class AsyncAPIKeyExpiryPolicy(AsyncAPIResource):
    @cached_property
    def with_raw_response(self) -> AsyncAPIKeyExpiryPolicyWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncAPIKeyExpiryPolicyWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncAPIKeyExpiryPolicyWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncAPIKeyExpiryPolicyWithStreamingResponse(self)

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
    ) -> ProjectAPIKeyExpiryPolicy:
        """Retrieve the project's saved API key expiry limit and the effective limit.

        The
        shorter limit applies. If only one limit is set, it applies. When the limits are
        equal, `effective_max_expiry_seconds.source` is `project`. If
        `effective_max_expiry_seconds` is null, expiration is optional.

        Args:
          project_id: The ID of the project

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return await self._get(
            path_template("/organization/projects/{project_id}/api_key_expiry_policy", project_id=project_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=ProjectAPIKeyExpiryPolicy,
        )


class APIKeyExpiryPolicyWithRawResponse:
    def __init__(self, api_key_expiry_policy: APIKeyExpiryPolicy) -> None:
        self._api_key_expiry_policy = api_key_expiry_policy

        self.retrieve = _legacy_response.to_raw_response_wrapper(
            api_key_expiry_policy.retrieve,
        )


class AsyncAPIKeyExpiryPolicyWithRawResponse:
    def __init__(self, api_key_expiry_policy: AsyncAPIKeyExpiryPolicy) -> None:
        self._api_key_expiry_policy = api_key_expiry_policy

        self.retrieve = _legacy_response.async_to_raw_response_wrapper(
            api_key_expiry_policy.retrieve,
        )


class APIKeyExpiryPolicyWithStreamingResponse:
    def __init__(self, api_key_expiry_policy: APIKeyExpiryPolicy) -> None:
        self._api_key_expiry_policy = api_key_expiry_policy

        self.retrieve = to_streamed_response_wrapper(
            api_key_expiry_policy.retrieve,
        )


class AsyncAPIKeyExpiryPolicyWithStreamingResponse:
    def __init__(self, api_key_expiry_policy: AsyncAPIKeyExpiryPolicy) -> None:
        self._api_key_expiry_policy = api_key_expiry_policy

        self.retrieve = async_to_streamed_response_wrapper(
            api_key_expiry_policy.retrieve,
        )
