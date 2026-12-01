# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import Literal

import httpx2

from ...... import _legacy_response
from ......_types import Body, Omit, Query, Headers, NotGiven, omit, not_given
from ......_utils import path_template, maybe_transform, async_maybe_transform
from ......_compat import cached_property
from ......_resource import SyncAPIResource, AsyncAPIResource
from ......_response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from ......pagination import SyncTokenPage, AsyncTokenPage
from ......_base_client import AsyncPaginator, make_request_options
from ......types.admin.organization.projects.health import (
    alert_rule_list_params,
    alert_rule_create_params,
    alert_rule_delete_params,
    alert_rule_update_params,
)
from ......types.admin.organization.health.health_alert_rule import HealthAlertRule
from ......types.admin.organization.health.deleted_health_alert_rule import DeletedHealthAlertRule

__all__ = ["AlertRules", "AsyncAlertRules"]


class AlertRules(SyncAPIResource):
    @cached_property
    def with_raw_response(self) -> AlertRulesWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AlertRulesWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AlertRulesWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AlertRulesWithStreamingResponse(self)

    def create(
        self,
        project_id: str,
        *,
        condition: alert_rule_create_params.Condition,
        name: str,
        enabled: Optional[bool] | Omit = omit,
        filters: Optional[alert_rule_create_params.Filters] | Omit = omit,
        notifications: Optional[alert_rule_create_params.Notifications] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> HealthAlertRule:
        """Create a project-owned health alert rule.

        Project filters are bound to the URL
        project.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return self._post(
            path_template("/organization/projects/{project_id}/health/alert_rules", project_id=project_id),
            body=maybe_transform(
                {
                    "condition": condition,
                    "name": name,
                    "enabled": enabled,
                    "filters": filters,
                    "notifications": notifications,
                },
                alert_rule_create_params.AlertRuleCreateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=HealthAlertRule,
        )

    def retrieve(
        self,
        alert_rule_id: str,
        *,
        project_id: str,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> HealthAlertRule:
        """
        Retrieve the current configuration of a health alert rule owned by this project.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        if not alert_rule_id:
            raise ValueError(f"Expected a non-empty value for `alert_rule_id` but received {alert_rule_id!r}")
        return self._get(
            path_template(
                "/organization/projects/{project_id}/health/alert_rules/{alert_rule_id}",
                project_id=project_id,
                alert_rule_id=alert_rule_id,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=HealthAlertRule,
        )

    def update(
        self,
        alert_rule_id: str,
        *,
        project_id: str,
        expected_version: int,
        condition: alert_rule_update_params.Condition | Omit = omit,
        enabled: bool | Omit = omit,
        filters: alert_rule_update_params.Filters | Omit = omit,
        name: str | Omit = omit,
        notifications: alert_rule_update_params.Notifications | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> HealthAlertRule:
        """Update a project-owned health alert rule using its current version.

        Omitted
        fields are preserved.

        Args:
          condition: Update settings for the current condition type. To change the type, create a new
              alert rule.

          notifications: Partially update notification settings. Omitted channels and fields retain their
              current values. An empty object resets both channels to disabled.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        if not alert_rule_id:
            raise ValueError(f"Expected a non-empty value for `alert_rule_id` but received {alert_rule_id!r}")
        return self._post(
            path_template(
                "/organization/projects/{project_id}/health/alert_rules/{alert_rule_id}",
                project_id=project_id,
                alert_rule_id=alert_rule_id,
            ),
            body=maybe_transform(
                {
                    "expected_version": expected_version,
                    "condition": condition,
                    "enabled": enabled,
                    "filters": filters,
                    "name": name,
                    "notifications": notifications,
                },
                alert_rule_update_params.AlertRuleUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=HealthAlertRule,
        )

    def list(
        self,
        project_id: str,
        *,
        enabled: bool | Omit = omit,
        limit: int | Omit = omit,
        page: str | Omit = omit,
        type: Literal["error_rate", "prompt_cache_hit_rate", "rate_limit_utilization", "service_tier_fallback_rate"]
        | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> SyncTokenPage[HealthAlertRule]:
        """List health alert rules owned by this project.

        Follow next even when a page has
        no data.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return self._get_api_list(
            path_template("/organization/projects/{project_id}/health/alert_rules", project_id=project_id),
            page=SyncTokenPage[HealthAlertRule],
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "enabled": enabled,
                        "limit": limit,
                        "page": page,
                        "type": type,
                    },
                    alert_rule_list_params.AlertRuleListParams,
                ),
                security={"admin_api_key_auth": True},
            ),
            model=HealthAlertRule,
        )

    def delete(
        self,
        alert_rule_id: str,
        *,
        project_id: str,
        expected_version: int,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> DeletedHealthAlertRule:
        """
        Delete a project-owned health alert rule using its current version.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        if not alert_rule_id:
            raise ValueError(f"Expected a non-empty value for `alert_rule_id` but received {alert_rule_id!r}")
        return self._delete(
            path_template(
                "/organization/projects/{project_id}/health/alert_rules/{alert_rule_id}",
                project_id=project_id,
                alert_rule_id=alert_rule_id,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {"expected_version": expected_version}, alert_rule_delete_params.AlertRuleDeleteParams
                ),
                security={"admin_api_key_auth": True},
            ),
            cast_to=DeletedHealthAlertRule,
        )


class AsyncAlertRules(AsyncAPIResource):
    @cached_property
    def with_raw_response(self) -> AsyncAlertRulesWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncAlertRulesWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncAlertRulesWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncAlertRulesWithStreamingResponse(self)

    async def create(
        self,
        project_id: str,
        *,
        condition: alert_rule_create_params.Condition,
        name: str,
        enabled: Optional[bool] | Omit = omit,
        filters: Optional[alert_rule_create_params.Filters] | Omit = omit,
        notifications: Optional[alert_rule_create_params.Notifications] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> HealthAlertRule:
        """Create a project-owned health alert rule.

        Project filters are bound to the URL
        project.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return await self._post(
            path_template("/organization/projects/{project_id}/health/alert_rules", project_id=project_id),
            body=await async_maybe_transform(
                {
                    "condition": condition,
                    "name": name,
                    "enabled": enabled,
                    "filters": filters,
                    "notifications": notifications,
                },
                alert_rule_create_params.AlertRuleCreateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=HealthAlertRule,
        )

    async def retrieve(
        self,
        alert_rule_id: str,
        *,
        project_id: str,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> HealthAlertRule:
        """
        Retrieve the current configuration of a health alert rule owned by this project.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        if not alert_rule_id:
            raise ValueError(f"Expected a non-empty value for `alert_rule_id` but received {alert_rule_id!r}")
        return await self._get(
            path_template(
                "/organization/projects/{project_id}/health/alert_rules/{alert_rule_id}",
                project_id=project_id,
                alert_rule_id=alert_rule_id,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=HealthAlertRule,
        )

    async def update(
        self,
        alert_rule_id: str,
        *,
        project_id: str,
        expected_version: int,
        condition: alert_rule_update_params.Condition | Omit = omit,
        enabled: bool | Omit = omit,
        filters: alert_rule_update_params.Filters | Omit = omit,
        name: str | Omit = omit,
        notifications: alert_rule_update_params.Notifications | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> HealthAlertRule:
        """Update a project-owned health alert rule using its current version.

        Omitted
        fields are preserved.

        Args:
          condition: Update settings for the current condition type. To change the type, create a new
              alert rule.

          notifications: Partially update notification settings. Omitted channels and fields retain their
              current values. An empty object resets both channels to disabled.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        if not alert_rule_id:
            raise ValueError(f"Expected a non-empty value for `alert_rule_id` but received {alert_rule_id!r}")
        return await self._post(
            path_template(
                "/organization/projects/{project_id}/health/alert_rules/{alert_rule_id}",
                project_id=project_id,
                alert_rule_id=alert_rule_id,
            ),
            body=await async_maybe_transform(
                {
                    "expected_version": expected_version,
                    "condition": condition,
                    "enabled": enabled,
                    "filters": filters,
                    "name": name,
                    "notifications": notifications,
                },
                alert_rule_update_params.AlertRuleUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"admin_api_key_auth": True},
            ),
            cast_to=HealthAlertRule,
        )

    def list(
        self,
        project_id: str,
        *,
        enabled: bool | Omit = omit,
        limit: int | Omit = omit,
        page: str | Omit = omit,
        type: Literal["error_rate", "prompt_cache_hit_rate", "rate_limit_utilization", "service_tier_fallback_rate"]
        | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AsyncPaginator[HealthAlertRule, AsyncTokenPage[HealthAlertRule]]:
        """List health alert rules owned by this project.

        Follow next even when a page has
        no data.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        return self._get_api_list(
            path_template("/organization/projects/{project_id}/health/alert_rules", project_id=project_id),
            page=AsyncTokenPage[HealthAlertRule],
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "enabled": enabled,
                        "limit": limit,
                        "page": page,
                        "type": type,
                    },
                    alert_rule_list_params.AlertRuleListParams,
                ),
                security={"admin_api_key_auth": True},
            ),
            model=HealthAlertRule,
        )

    async def delete(
        self,
        alert_rule_id: str,
        *,
        project_id: str,
        expected_version: int,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> DeletedHealthAlertRule:
        """
        Delete a project-owned health alert rule using its current version.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not project_id:
            raise ValueError(f"Expected a non-empty value for `project_id` but received {project_id!r}")
        if not alert_rule_id:
            raise ValueError(f"Expected a non-empty value for `alert_rule_id` but received {alert_rule_id!r}")
        return await self._delete(
            path_template(
                "/organization/projects/{project_id}/health/alert_rules/{alert_rule_id}",
                project_id=project_id,
                alert_rule_id=alert_rule_id,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=await async_maybe_transform(
                    {"expected_version": expected_version}, alert_rule_delete_params.AlertRuleDeleteParams
                ),
                security={"admin_api_key_auth": True},
            ),
            cast_to=DeletedHealthAlertRule,
        )


class AlertRulesWithRawResponse:
    def __init__(self, alert_rules: AlertRules) -> None:
        self._alert_rules = alert_rules

        self.create = _legacy_response.to_raw_response_wrapper(
            alert_rules.create,
        )
        self.retrieve = _legacy_response.to_raw_response_wrapper(
            alert_rules.retrieve,
        )
        self.update = _legacy_response.to_raw_response_wrapper(
            alert_rules.update,
        )
        self.list = _legacy_response.to_raw_response_wrapper(
            alert_rules.list,
        )
        self.delete = _legacy_response.to_raw_response_wrapper(
            alert_rules.delete,
        )


class AsyncAlertRulesWithRawResponse:
    def __init__(self, alert_rules: AsyncAlertRules) -> None:
        self._alert_rules = alert_rules

        self.create = _legacy_response.async_to_raw_response_wrapper(
            alert_rules.create,
        )
        self.retrieve = _legacy_response.async_to_raw_response_wrapper(
            alert_rules.retrieve,
        )
        self.update = _legacy_response.async_to_raw_response_wrapper(
            alert_rules.update,
        )
        self.list = _legacy_response.async_to_raw_response_wrapper(
            alert_rules.list,
        )
        self.delete = _legacy_response.async_to_raw_response_wrapper(
            alert_rules.delete,
        )


class AlertRulesWithStreamingResponse:
    def __init__(self, alert_rules: AlertRules) -> None:
        self._alert_rules = alert_rules

        self.create = to_streamed_response_wrapper(
            alert_rules.create,
        )
        self.retrieve = to_streamed_response_wrapper(
            alert_rules.retrieve,
        )
        self.update = to_streamed_response_wrapper(
            alert_rules.update,
        )
        self.list = to_streamed_response_wrapper(
            alert_rules.list,
        )
        self.delete = to_streamed_response_wrapper(
            alert_rules.delete,
        )


class AsyncAlertRulesWithStreamingResponse:
    def __init__(self, alert_rules: AsyncAlertRules) -> None:
        self._alert_rules = alert_rules

        self.create = async_to_streamed_response_wrapper(
            alert_rules.create,
        )
        self.retrieve = async_to_streamed_response_wrapper(
            alert_rules.retrieve,
        )
        self.update = async_to_streamed_response_wrapper(
            alert_rules.update,
        )
        self.list = async_to_streamed_response_wrapper(
            alert_rules.list,
        )
        self.delete = async_to_streamed_response_wrapper(
            alert_rules.delete,
        )
