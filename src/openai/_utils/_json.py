import json
from typing import Any
from datetime import datetime
from typing_extensions import override

import pydantic

from .._compat import model_dump


def _should_encode_chunks(obj: Any) -> bool:
    # The incremental encoder pays per field. Only use it on small trees
    # of plain JSON values with substantial ASCII content, such as inline media.
    pending = [obj]
    budget = 512
    ascii_size = 0
    wide = False
    while pending:
        value = pending.pop()
        typ = type(value)
        if typ is str:
            if not value.isascii():
                wide = True
            else:
                ascii_size += len(value)
        elif typ is list or typ is dict:
            budget -= len(value)
            if budget < 0:
                return False
            pending.extend(value)
            if typ is dict:
                pending.extend(value.values())
        elif value is not None and typ is not int and typ is not bool and typ is not float:
            return False
    return wide and ascii_size >= 1024 * 1024


def openapi_dumps(obj: Any) -> bytes:
    """
    Serialize an object to UTF-8 encoded JSON bytes.

    Extends the standard json.dumps with support for additional types
    commonly used in the SDK, such as `datetime`, `pydantic.BaseModel`, etc.
    """
    encoder = _CustomEncoder(
        # Uses the same defaults as httpx's JSON serialization
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )
    if _should_encode_chunks(obj):
        # A non-ASCII prompt can widen the entire temporary JSON string,
        # including unrelated base64 data. Keep each field narrow instead.
        try:
            return b"".join(part.encode() for part in encoder.iterencode(obj))
        except (ValueError, RecursionError):
            # Preserve the original encoder's error order and nesting support.
            pass
    return encoder.encode(obj).encode()


class _CustomEncoder(json.JSONEncoder):
    @override
    def default(self, o: Any) -> Any:
        if isinstance(o, datetime):
            return o.isoformat()
        if isinstance(o, pydantic.BaseModel):
            return model_dump(o, exclude_unset=True, mode="json", by_alias=True)
        return super().default(o)
