import json
from typing import Any, Literal
from datetime import datetime
from typing_extensions import override

import pydantic

from .._compat import PYDANTIC_V1, model_dump


def _media_encoding(obj: Any) -> Literal["bytes", "chunks"] | None:
    # Limit the scan to small trees of plain JSON values. Large ASCII strings
    # (e.g. base64) can be encoded without a full intermediate JSON string.
    pending = [obj]
    budget = 512
    ascii_size = 0
    wide = False
    direct = not PYDANTIC_V1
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
                return None
            pending.extend(value)
            if typ is dict:
                pending.extend(value.values())
                # Non-string keys can have different wire spellings.
                if direct and not all(type(key) is str for key in value):
                    direct = False
        elif typ is float or (typ is int and value.bit_length() > 63):
            # Preserve the standard encoder's float spelling and integer digit limit.
            direct = False
        elif value is not None and typ is not int and typ is not bool:
            return None
    if ascii_size < 1024 * 1024:
        return None
    if direct:
        return "bytes"
    return "chunks" if wide else None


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
    encoding = _media_encoding(obj)
    if encoding is not None:
        # A non-ASCII prompt can widen the entire temporary JSON string,
        # including unrelated base64 data. Keep each field narrow instead.
        try:
            if encoding == "bytes":
                from pydantic_core import to_json

                return to_json(obj)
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
