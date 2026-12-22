# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["ChatCompletionContentPartImageParam", "ImageURL", "PromptCacheBreakpoint"]


class ImageURL(TypedDict, total=False):
    url: Required[str]
    """A fully qualified image URL or a Base64 data URL with the image's media type.

    For a PNG, prefix the Base64 data with `data:image/png;base64,`.
    """

    detail: Literal["auto", "low", "high", "original"]
    """Specifies the detail level of the image.

    Learn more in the
    [Vision guide](https://developers.openai.com/api/docs/guides/images-vision#choose-an-image-detail-level).
    """


class PromptCacheBreakpoint(TypedDict, total=False):
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """

    mode: Required[Literal["explicit"]]
    """The breakpoint mode. Always `explicit`."""

    ttl: Literal["30m", "12h"]
    """The minimum lifetime of this cache breakpoint. Defaults to the request TTL."""


class ChatCompletionContentPartImageParam(TypedDict, total=False):
    """
    Learn about [image inputs](https://developers.openai.com/api/docs/guides/images-vision).
    """

    image_url: Required[ImageURL]

    type: Required[Literal["image_url"]]
    """The type of the content part."""

    prompt_cache_breakpoint: PromptCacheBreakpoint
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's
    `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """
