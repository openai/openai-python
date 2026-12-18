import sys
import json
from typing import Any, Literal
from datetime import datetime
from typing_extensions import override

import httpx2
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


_HTTPX2_JSON = httpx2.Response.json


def parse_response_json(response: httpx2.Response) -> Any:
    if (
        type(response) is httpx2.Response
        # A decoder on the instance or class can proxy the original method, including __func__.
        and "json" not in vars(response)
        and vars(httpx2.Response).get("json") is _HTTPX2_JSON
        and getattr(response.json, "__func__", None) is _HTTPX2_JSON
        and not hasattr(_HTTPX2_JSON, "__wrapped__")
        and len(response.content) >= 1024 * 1024
        # A wrapper installed before import can copy __module__ via functools.wraps.
        and getattr(_HTTPX2_JSON, "__globals__", {}).get("__name__") == "httpx2._models"
        # Jiter uses the default integer digit limit regardless of process overrides.
        and (
            not hasattr(sys, "get_int_max_str_digits")
            or sys.get_int_max_str_digits() == sys.int_info.default_max_str_digits
        )
    ):
        from jiter import from_json

        try:
            # Parse bytes without a temporary Unicode copy of the entire body.
            return from_json(response.content, cache_mode="keys", allow_inf_nan=False)
        except ValueError:
            # Preserve HTTPX's supported encodings, nesting depth and JSON errors.
            pass
    return response.json()
