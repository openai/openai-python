# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["ChatCompletionContentPartImage", "ImageURL", "PromptCacheBreakpoint"]


class ImageURL(BaseModel):
    url: str
    """A fully qualified image URL or a Base64 data URL with the image's media type.

    For a PNG, prefix the Base64 data with `data:image/png;base64,`.
    """

    detail: Optional[Literal["auto", "low", "high", "original"]] = None
    """Specifies the detail level of the image.

    Learn more in the
    [Vision guide](https://developers.openai.com/api/docs/guides/images-vision#choose-an-image-detail-level).
    """


class PromptCacheBreakpoint(BaseModel):
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """

    mode: Literal["explicit"]
    """The breakpoint mode. Always `explicit`."""

    ttl: Optional[Literal["30m", "12h"]] = None
    """The minimum lifetime of this cache breakpoint. Defaults to the request TTL."""


class ChatCompletionContentPartImage(BaseModel):
    """
    Learn about [image inputs](https://developers.openai.com/api/docs/guides/images-vision).
    """

    image_url: ImageURL

    type: Literal["image_url"]
    """The type of the content part."""

    prompt_cache_breakpoint: Optional[PromptCacheBreakpoint] = None
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's
    `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """
