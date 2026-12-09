# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union, Optional
from typing_extensions import Literal

from .._models import BaseModel

__all__ = ["ImageGenCompletedEvent", "Usage", "UsageInputTokensDetails"]


class UsageInputTokensDetails(BaseModel):
    """The input tokens detailed information for the image generation."""

    image_tokens: int
    """The number of image tokens in the input prompt."""

    text_tokens: int
    """The number of text tokens in the input prompt."""


class Usage(BaseModel):
    """
    For the GPT image models only, the token usage information for the image generation.
    """

    input_tokens: int
    """The number of tokens (images and text) in the input prompt."""

    input_tokens_details: UsageInputTokensDetails
    """The input tokens detailed information for the image generation."""

    output_tokens: int
    """The number of image tokens in the output image."""

    total_tokens: int
    """The total number of tokens (images and text) used for the image generation."""


class ImageGenCompletedEvent(BaseModel):
    """Emitted when image generation has completed and the final image is available."""

    b64_json: str
    """Base64-encoded image data, suitable for rendering as an image."""

    background: Literal["transparent", "opaque", "auto"]
    """The background setting for the generated image."""

    created_at: int
    """The Unix timestamp when the event was created."""

    output_format: Literal["png", "webp", "jpeg"]
    """The output format for the generated image."""

    quality: Literal["low", "medium", "high", "xhigh", "max", "auto"]
    """The quality setting for the generated image."""

    size: Union[str, Literal["1024x1024", "1024x1536", "1536x1024", "auto"]]
    """The image dimensions as a `WIDTHxHEIGHT` string, for example `1536x864`."""

    type: Literal["image_generation.completed"]
    """The type of the event. Always `image_generation.completed`."""

    usage: Usage
    """
    For the GPT image models only, the token usage information for the image
    generation.
    """

    model: Optional[str] = None
    """The image model ID for this request.

    For some model names, the API returns a dated version. For example, requesting
    `gpt-image-2` returns `gpt-image-2-2026-04-21`. Otherwise, the API returns the
    requested model ID or the endpoint’s default model ID.
    """

    safety_identifier: Optional[str] = None
    """The effective safety identifier used for safety monitoring and abuse detection.

    This is the non-empty `safety_identifier` from the request, or the deprecated
    `user` value when `safety_identifier` is omitted, null, or empty.
    """
