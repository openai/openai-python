# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from .alerts import (
    Alerts,
    AsyncAlerts,
    AlertsWithRawResponse,
    AsyncAlertsWithRawResponse,
    AlertsWithStreamingResponse,
    AsyncAlertsWithStreamingResponse,
)
from .alert_rules import (
    AlertRules,
    AsyncAlertRules,
    AlertRulesWithRawResponse,
    AsyncAlertRulesWithRawResponse,
    AlertRulesWithStreamingResponse,
    AsyncAlertRulesWithStreamingResponse,
)
from ......_compat import cached_property
from ......_resource import SyncAPIResource, AsyncAPIResource

__all__ = ["Health", "AsyncHealth"]


class Health(SyncAPIResource):
    @cached_property
    def alerts(self) -> Alerts:
        return Alerts(self._client)

    @cached_property
    def alert_rules(self) -> AlertRules:
        return AlertRules(self._client)

    @cached_property
    def with_raw_response(self) -> HealthWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return HealthWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> HealthWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return HealthWithStreamingResponse(self)


class AsyncHealth(AsyncAPIResource):
    @cached_property
    def alerts(self) -> AsyncAlerts:
        return AsyncAlerts(self._client)

    @cached_property
    def alert_rules(self) -> AsyncAlertRules:
        return AsyncAlertRules(self._client)

    @cached_property
    def with_raw_response(self) -> AsyncHealthWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncHealthWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncHealthWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncHealthWithStreamingResponse(self)


class HealthWithRawResponse:
    def __init__(self, health: Health) -> None:
        self._health = health

    @cached_property
    def alerts(self) -> AlertsWithRawResponse:
        return AlertsWithRawResponse(self._health.alerts)

    @cached_property
    def alert_rules(self) -> AlertRulesWithRawResponse:
        return AlertRulesWithRawResponse(self._health.alert_rules)


class AsyncHealthWithRawResponse:
    def __init__(self, health: AsyncHealth) -> None:
        self._health = health

    @cached_property
    def alerts(self) -> AsyncAlertsWithRawResponse:
        return AsyncAlertsWithRawResponse(self._health.alerts)

    @cached_property
    def alert_rules(self) -> AsyncAlertRulesWithRawResponse:
        return AsyncAlertRulesWithRawResponse(self._health.alert_rules)


class HealthWithStreamingResponse:
    def __init__(self, health: Health) -> None:
        self._health = health

    @cached_property
    def alerts(self) -> AlertsWithStreamingResponse:
        return AlertsWithStreamingResponse(self._health.alerts)

    @cached_property
    def alert_rules(self) -> AlertRulesWithStreamingResponse:
        return AlertRulesWithStreamingResponse(self._health.alert_rules)


class AsyncHealthWithStreamingResponse:
    def __init__(self, health: AsyncHealth) -> None:
        self._health = health

    @cached_property
    def alerts(self) -> AsyncAlertsWithStreamingResponse:
        return AsyncAlertsWithStreamingResponse(self._health.alerts)

    @cached_property
    def alert_rules(self) -> AsyncAlertRulesWithStreamingResponse:
        return AsyncAlertRulesWithStreamingResponse(self._health.alert_rules)
