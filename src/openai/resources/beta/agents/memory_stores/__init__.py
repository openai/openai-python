# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

import typing as _t

if _t.TYPE_CHECKING:
    from .notes import (
        Notes as Notes,
        AsyncNotes as AsyncNotes,
        NotesWithRawResponse as NotesWithRawResponse,
        AsyncNotesWithRawResponse as AsyncNotesWithRawResponse,
        NotesWithStreamingResponse as NotesWithStreamingResponse,
        AsyncNotesWithStreamingResponse as AsyncNotesWithStreamingResponse,
    )
    from .memory_stores import (
        MemoryStores as MemoryStores,
        AsyncMemoryStores as AsyncMemoryStores,
        MemoryStoresWithRawResponse as MemoryStoresWithRawResponse,
        AsyncMemoryStoresWithRawResponse as AsyncMemoryStoresWithRawResponse,
        MemoryStoresWithStreamingResponse as MemoryStoresWithStreamingResponse,
        AsyncMemoryStoresWithStreamingResponse as AsyncMemoryStoresWithStreamingResponse,
    )

else:
    _EXPORTS = {
        "Notes": (".notes", "Notes"),
        "AsyncNotes": (".notes", "AsyncNotes"),
        "NotesWithRawResponse": (".notes", "NotesWithRawResponse"),
        "AsyncNotesWithRawResponse": (".notes", "AsyncNotesWithRawResponse"),
        "NotesWithStreamingResponse": (".notes", "NotesWithStreamingResponse"),
        "AsyncNotesWithStreamingResponse": (".notes", "AsyncNotesWithStreamingResponse"),
        "MemoryStores": (".memory_stores", "MemoryStores"),
        "AsyncMemoryStores": (".memory_stores", "AsyncMemoryStores"),
        "MemoryStoresWithRawResponse": (".memory_stores", "MemoryStoresWithRawResponse"),
        "AsyncMemoryStoresWithRawResponse": (".memory_stores", "AsyncMemoryStoresWithRawResponse"),
        "MemoryStoresWithStreamingResponse": (".memory_stores", "MemoryStoresWithStreamingResponse"),
        "AsyncMemoryStoresWithStreamingResponse": (".memory_stores", "AsyncMemoryStoresWithStreamingResponse"),
    }
    _SUBMODULES = {
        "memory_stores",
        "notes",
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
    "Notes",
    "AsyncNotes",
    "NotesWithRawResponse",
    "AsyncNotesWithRawResponse",
    "NotesWithStreamingResponse",
    "AsyncNotesWithStreamingResponse",
    "MemoryStores",
    "AsyncMemoryStores",
    "MemoryStoresWithRawResponse",
    "AsyncMemoryStoresWithRawResponse",
    "MemoryStoresWithStreamingResponse",
    "AsyncMemoryStoresWithStreamingResponse",
]
