# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

import typing as _t

if _t.TYPE_CHECKING:
    from .alerts import (
        Alerts as Alerts,
        AsyncAlerts as AsyncAlerts,
        AlertsWithRawResponse as AlertsWithRawResponse,
        AsyncAlertsWithRawResponse as AsyncAlertsWithRawResponse,
        AlertsWithStreamingResponse as AlertsWithStreamingResponse,
        AsyncAlertsWithStreamingResponse as AsyncAlertsWithStreamingResponse,
    )
    from .health import (
        Health as Health,
        AsyncHealth as AsyncHealth,
        HealthWithRawResponse as HealthWithRawResponse,
        AsyncHealthWithRawResponse as AsyncHealthWithRawResponse,
        HealthWithStreamingResponse as HealthWithStreamingResponse,
        AsyncHealthWithStreamingResponse as AsyncHealthWithStreamingResponse,
    )
    from .alert_rules import (
        AlertRules as AlertRules,
        AsyncAlertRules as AsyncAlertRules,
        AlertRulesWithRawResponse as AlertRulesWithRawResponse,
        AsyncAlertRulesWithRawResponse as AsyncAlertRulesWithRawResponse,
        AlertRulesWithStreamingResponse as AlertRulesWithStreamingResponse,
        AsyncAlertRulesWithStreamingResponse as AsyncAlertRulesWithStreamingResponse,
    )

else:
    _EXPORTS = {
        "Alerts": (".alerts", "Alerts"),
        "AsyncAlerts": (".alerts", "AsyncAlerts"),
        "AlertsWithRawResponse": (".alerts", "AlertsWithRawResponse"),
        "AsyncAlertsWithRawResponse": (".alerts", "AsyncAlertsWithRawResponse"),
        "AlertsWithStreamingResponse": (".alerts", "AlertsWithStreamingResponse"),
        "AsyncAlertsWithStreamingResponse": (".alerts", "AsyncAlertsWithStreamingResponse"),
        "AlertRules": (".alert_rules", "AlertRules"),
        "AsyncAlertRules": (".alert_rules", "AsyncAlertRules"),
        "AlertRulesWithRawResponse": (".alert_rules", "AlertRulesWithRawResponse"),
        "AsyncAlertRulesWithRawResponse": (".alert_rules", "AsyncAlertRulesWithRawResponse"),
        "AlertRulesWithStreamingResponse": (".alert_rules", "AlertRulesWithStreamingResponse"),
        "AsyncAlertRulesWithStreamingResponse": (".alert_rules", "AsyncAlertRulesWithStreamingResponse"),
        "Health": (".health", "Health"),
        "AsyncHealth": (".health", "AsyncHealth"),
        "HealthWithRawResponse": (".health", "HealthWithRawResponse"),
        "AsyncHealthWithRawResponse": (".health", "AsyncHealthWithRawResponse"),
        "HealthWithStreamingResponse": (".health", "HealthWithStreamingResponse"),
        "AsyncHealthWithStreamingResponse": (".health", "AsyncHealthWithStreamingResponse"),
    }
    _SUBMODULES = {
        "alert_rules",
        "alerts",
        "health",
    }

    def __getattr__(name: str) -> _t.Any:
        import importlib

        if name in _EXPORTS:
            module_name, symbol_name = _EXPORTS[name]
            value = getattr(importlib.import_module(module_name, __name__), symbol_name)
        elif name in _SUBMODULES:
            value = importlib.import_module(f".{name}", __name__)
        else:
            raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
        globals()[name] = value
        return value

    def __dir__() -> list[str]:
        return sorted(set(globals()) | set(_EXPORTS) | _SUBMODULES)


__all__ = [
    "Alerts",
    "AsyncAlerts",
    "AlertsWithRawResponse",
    "AsyncAlertsWithRawResponse",
    "AlertsWithStreamingResponse",
    "AsyncAlertsWithStreamingResponse",
    "AlertRules",
    "AsyncAlertRules",
    "AlertRulesWithRawResponse",
    "AsyncAlertRulesWithRawResponse",
    "AlertRulesWithStreamingResponse",
    "AsyncAlertRulesWithStreamingResponse",
    "Health",
    "AsyncHealth",
    "HealthWithRawResponse",
    "AsyncHealthWithRawResponse",
    "HealthWithStreamingResponse",
    "AsyncHealthWithStreamingResponse",
]
