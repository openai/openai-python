"""Variant of httpx_aiohttp for `httpx2 <https://github.com/pydantic/httpx2>`_.

Requires the optional ``httpx2`` dependency: ``pip install httpx-aiohttp[httpx2]``.
"""

from typing import TYPE_CHECKING

from .client import Httpx2AiohttpClient

if TYPE_CHECKING:
    from .transport import AiohttpTransport


__all__ = ["AiohttpTransport", "Httpx2AiohttpClient"]


def __getattr__(name: str) -> object:
    if name == "AiohttpTransport":
        from .transport import AiohttpTransport

        return AiohttpTransport
    raise AttributeError(name)
