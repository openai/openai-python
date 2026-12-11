# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import Required, TypedDict

__all__ = ["BetaResponseVideoFrameOptionsParam", "Crop", "Size"]


class Crop(TypedDict, total=False):
    """
    A rectangle in full-resolution display pixels measured from the top-left corner of the source. Apply the crop before resizing.
    """

    height: Required[int]

    width: Required[int]

    x: Required[int]

    y: Required[int]


class Size(TypedDict, total=False):
    """The output frame dimensions in pixels after cropping."""

    height: Required[int]

    width: Required[int]


class BetaResponseVideoFrameOptionsParam(TypedDict, total=False):
    """Frame sampling, resizing, and crop options for a video read."""

    fps: Required[float]
    """The requested frame sampling rate in frames per second."""

    crop: Optional[Crop]
    """
    A rectangle in full-resolution display pixels measured from the top-left corner
    of the source. Apply the crop before resizing.
    """

    size: Optional[Size]
    """The output frame dimensions in pixels after cropping."""
