# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

import typing as _t

if _t.TYPE_CHECKING:
    from .sessions import (
        Sessions as Sessions,
        AsyncSessions as AsyncSessions,
        SessionsWithRawResponse as SessionsWithRawResponse,
        AsyncSessionsWithRawResponse as AsyncSessionsWithRawResponse,
        SessionsWithStreamingResponse as SessionsWithStreamingResponse,
        AsyncSessionsWithStreamingResponse as AsyncSessionsWithStreamingResponse,
    )
    from .history_stores import (
        HistoryStores as HistoryStores,
        AsyncHistoryStores as AsyncHistoryStores,
        HistoryStoresWithRawResponse as HistoryStoresWithRawResponse,
        AsyncHistoryStoresWithRawResponse as AsyncHistoryStoresWithRawResponse,
        HistoryStoresWithStreamingResponse as HistoryStoresWithStreamingResponse,
        AsyncHistoryStoresWithStreamingResponse as AsyncHistoryStoresWithStreamingResponse,
    )

else:
    _EXPORTS = {
        "Sessions": (".sessions", "Sessions"),
        "AsyncSessions": (".sessions", "AsyncSessions"),
        "SessionsWithRawResponse": (".sessions", "SessionsWithRawResponse"),
        "AsyncSessionsWithRawResponse": (".sessions", "AsyncSessionsWithRawResponse"),
        "SessionsWithStreamingResponse": (".sessions", "SessionsWithStreamingResponse"),
        "AsyncSessionsWithStreamingResponse": (".sessions", "AsyncSessionsWithStreamingResponse"),
        "HistoryStores": (".history_stores", "HistoryStores"),
        "AsyncHistoryStores": (".history_stores", "AsyncHistoryStores"),
        "HistoryStoresWithRawResponse": (".history_stores", "HistoryStoresWithRawResponse"),
        "AsyncHistoryStoresWithRawResponse": (".history_stores", "AsyncHistoryStoresWithRawResponse"),
        "HistoryStoresWithStreamingResponse": (".history_stores", "HistoryStoresWithStreamingResponse"),
        "AsyncHistoryStoresWithStreamingResponse": (".history_stores", "AsyncHistoryStoresWithStreamingResponse"),
    }
    _SUBMODULES = {
        "history_stores",
        "sessions",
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
    "Sessions",
    "AsyncSessions",
    "SessionsWithRawResponse",
    "AsyncSessionsWithRawResponse",
    "SessionsWithStreamingResponse",
    "AsyncSessionsWithStreamingResponse",
    "HistoryStores",
    "AsyncHistoryStores",
    "HistoryStoresWithRawResponse",
    "AsyncHistoryStoresWithRawResponse",
    "HistoryStoresWithStreamingResponse",
    "AsyncHistoryStoresWithStreamingResponse",
]
