# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Iterable, Optional
from typing_extensions import Literal, Required, TypedDict

from .._types import FileTypes, SequenceNotStr
from .image_model import ImageModel

__all__ = [
    "ImageEditParamsBase",
    "Image",
    "Svg",
    "SvgReasoning",
    "ImageEditParamsNonStreaming",
    "ImageEditParamsStreaming",
]


class ImageEditParamsBase(TypedDict, total=False):
    prompt: Required[str]
    """A text description of the desired image(s).

    The maximum length is 32000 characters for the GPT image models.
    """

    background: Optional[Literal["transparent", "opaque", "auto"]]
    """Allows to set transparency for the background of the generated image(s).

    Must be one of `transparent`, `opaque`, or `auto` (default value). When `auto`
    is used, the model will automatically determine the best background for the
    image.

    `gpt-image-2.5-sunburst` and `gpt-image-2.5-flare`, including their `2026-09-08`
    snapshots, support `opaque` and `transparent` backgrounds. Transparent
    backgrounds are available for supported GPT Image models. For `gpt-image-2` and
    `gpt-image-2-2026-04-21`, this support is in preview. When using `transparent`,
    set the output format to `png` or `webp`.
    """

    complexity: Optional[Literal["low", "medium", "high"]]
    """Computation spent planning the image, independently of rendering quality.

    Uses the image model's configured default when omitted. For SVG output, controls
    the reference image, independently of the SVG author's reasoning.
    """

    encrypted_edit_state: str
    """To help preserve details, send the latest image and its edit state unchanged.

    Put that image first.
    """

    frame_count: Optional[int]
    """Number of frames for GIF output.

    Accepts integers from 2 through 16. Defaults to 9 when omitted. Only supported
    with output_format=gif. The requested size must satisfy the selected model's GIF
    size limits. GIF output does not support streaming, partial images, masks, or
    custom output compression. Requires access to the GIF preview for the selected
    model.
    """

    frame_duration_ms: Optional[int]
    """Requested delay per GIF frame, in milliseconds.

    Defaults to 200 when omitted. GIF output rounds to the nearest 10 ms and caps
    the encoded delay at 655,350 ms per frame. Only supported with
    output_format=gif.
    """

    image: Union[FileTypes, SequenceNotStr[FileTypes]]
    """Supply up to 16 input images.

    Each must be a PNG, WebP, or JPEG file smaller than 50 MB.
    """

    images: Iterable[Image]
    """The images to edit.

    This field is required unless you continue a stored edit with
    `previous_request_id`. For a standard edit, you can provide up to 16 images as
    URLs, base64 data URLs, or file IDs.
    """

    input_fidelity: Optional[Literal["high", "low"]]
    """Legacy control for matching the style and features of input images.

    Omit this parameter for GPT Image 2 and later.
    """

    markup: FileTypes
    """A transparent PNG overlaid on the first image to guide the edit.

    Must match that image's dimensions after orientation and contain transparent
    pixels. Supported by GPT Image 2.5 and 2.6. Cannot be combined with `mask`.
    """

    mask: FileTypes
    """An additional image whose fully transparent areas (e.g.

    where alpha is zero) indicate where `image` should be edited. If there are
    multiple images provided, the mask will be applied on the first image. Must be a
    valid PNG file, less than 4MB, and have the same dimensions as `image`.
    """

    model: Union[str, ImageModel, None]
    """
    Use `gpt-image-2.6-flare` for quick iterations or `gpt-image-2.6-sunburst` for
    fine detail. Specify the model explicitly.

    Deprecated values:

    - "gpt-image-1.5", "gpt-image-1-mini", "chatgpt-image-latest": Announced
      shutdown date: 2026-12-01. See
      https://developers.openai.com/api/docs/deprecations for details and
      recommended replacements.
    - "gpt-image-2", "gpt-image-2-2026-04-21": Announced shutdown date: 2027-02-10.
      See https://developers.openai.com/api/docs/deprecations for details and
      recommended replacements.
    - "gpt-image-1": GPT Image 1 was shut down on October 23, 2026. Use
      gpt-image-2.6-sunburst or gpt-image-2.6-flare instead.
    - "dall-e-2", "dall-e-3": This model was retired on May 12, 2026. Use a GPT
      image model instead.
    """

    moderation: Literal["auto", "low"]
    """Controls content filtering for GPT Image edits.

    Use `auto` for standard filtering or `low` for less restrictive filtering.
    """

    n: Optional[int]
    """The number of images to generate. Must be between 1 and 10."""

    output_compression: Optional[int]
    """The compression level (0-100%) for the generated images.

    This parameter is only supported for the GPT image models with the `webp` or
    `jpeg` output formats, and defaults to 100.
    """

    output_format: Optional[Literal["png", "webp", "jpeg", "gif", "svg"]]
    """The format in which the generated images are returned.

    This parameter is only supported for the GPT image models. The default value is
    `png`. SVG output requires a supported image model and project access.
    """

    partial_images: Optional[int]
    """The number of partial images to generate.

    This parameter is used for streaming responses that return partial images. Value
    must be between 0 and 3. When set to 0, the response will be a single image sent
    in one streaming event.

    Note that the final image may be sent before the full number of partial images
    are generated if the full image is generated more quickly.
    """

    previous_request_id: str
    """
    To continue a stored edit in the same project, use the value of its
    `x-request-id` response header. Send a new `prompt` in a JSON request. Omit
    `images` to reuse the stored images. Your organization must have access to
    stored edits. If Zero Data Retention (ZDR) applies to your organization or
    project, the API ignores `previous_request_id` and requires `images`.
    """

    quality: Optional[Literal["low", "medium", "high", "xhigh", "max", "auto", "standard"]]
    """Output quality defaults to `auto`.

    Choose `low`, `medium`, or `high`. GPT Image 2.6 and 2.5 Sunburst and Flare also
    support `xhigh` and `max`.

    Deprecated values:

    - "standard": This quality was only supported by retired DALL·E models. Use a
      GPT image quality instead.
    """

    response_format: Optional[Literal["url", "b64_json"]]
    """Legacy response format parameter for retired image models.

    Unsupported for GPT image models, which always return base64-encoded images.
    """

    safety_identifier: Optional[str]
    """
    A stable identifier for an end user in your organization, used for safety
    monitoring and abuse detection. Hash a username or email address to avoid
    sending identifying information. A non-empty value takes precedence over the
    deprecated `user` parameter. If omitted, null, or empty, the API uses `user`
    when available.
    [Learn more](https://developers.openai.com/api/docs/guides/safety-best-practices#implement-safety-identifiers).
    """

    size: Union[str, Literal["1024x1024", "1536x1024", "1024x1536", "auto", "256x256", "512x512"], None]
    """
    Use `auto` (default) or a standard size such as `1024x1024`, `1536x1024` or
    `1024x1536`. Sunburst and Flare also support custom `WIDTHxHEIGHT` sizes such as
    `1536x864`. The deprecated `gpt-image-2` and `gpt-image-2-2026-04-21` models
    support custom sizes until their scheduled shutdown on February 10, 2027. Both
    edges must be multiples of 16 and at most 3840 pixels. The aspect ratio must be
    between 1:3 and 3:1, with 655,360 to 8,294,400 pixels in total. For GPT Image
    2.5, resolutions above `2560x1440` are experimental.

    Deprecated values:

    - "256x256", "512x512": This legacy size suggestion is retained for SDK
      compatibility. Check the selected GPT image model's supported sizes.
    """

    store: bool
    """
    Set `store` to `true` to save this JSON edit for use with `previous_request_id`.

    When stored edits are enabled, the API saves eligible first edits on
    `gpt-image-2.6-sunburst` and edits with `previous_request_id` by default. Set
    `store` to `false` to skip saving this edit. Request IDs in a sequence expire 30
    days after the first saved edit.

    If Zero Data Retention (ZDR) applies to your organization or project, the API
    ignores `store` and does not save the edit.
    """

    svg: Optional[Svg]
    """Selects the author model and reasoning effort for `output_format=svg`.

    Supply `svg.model` when SVG model selection is enabled. Otherwise, omit this
    object. SVG output requires `n=1` and cannot use streaming, partial images, or
    output compression. Use multipart fields such as `svg[model]`.
    """

    user: str
    """Deprecated: use `safety_identifier` instead.

    This parameter remains accepted for backward compatibility and is used when
    `safety_identifier` is omitted, null, or empty.
    [Learn more](https://developers.openai.com/api/docs/guides/safety-best-practices#implement-safety-identifiers).
    """


class Image(TypedDict, total=False):
    """
    Reference an input image by either URL or uploaded file ID.
    Provide exactly one of `image_url` or `file_id`.
    """

    file_id: str
    """The File API ID of an uploaded image to use as input."""

    image_url: str
    """A fully qualified URL or base64-encoded data URL."""


class SvgReasoning(TypedDict, total=False):
    """Reasoning effort for SVG authoring.

    When omitted, uses the author model's default in both Images and Responses.
    """

    effort: Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]
    """Controls how much effort the model should spend on reasoning for this request."""


class Svg(TypedDict, total=False):
    """Selects the author model and reasoning effort for `output_format=svg`.

    Supply `svg.model` when SVG model selection is enabled. Otherwise, omit this object. SVG output requires `n=1` and cannot use streaming, partial images, or output compression. Use multipart fields such as `svg[model]`.
    """

    model: str

    reasoning: Optional[SvgReasoning]
    """Reasoning effort for SVG authoring.

    When omitted, uses the author model's default in both Images and Responses.
    """


class ImageEditParamsNonStreaming(ImageEditParamsBase, total=False):
    stream: Optional[Literal[False]]
    """Edit the image in streaming mode.

    Defaults to `false`. See the
    [Image generation guide](https://developers.openai.com/api/docs/guides/image-generation)
    for more information.
    """


class ImageEditParamsStreaming(ImageEditParamsBase):
    stream: Required[Literal[True]]
    """Edit the image in streaming mode.

    Defaults to `false`. See the
    [Image generation guide](https://developers.openai.com/api/docs/guides/image-generation)
    for more information.
    """


ImageEditParams = Union[ImageEditParamsNonStreaming, ImageEditParamsStreaming]
