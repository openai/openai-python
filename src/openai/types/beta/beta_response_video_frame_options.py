# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional

from ..._models import BaseModel

__all__ = ["BetaResponseVideoFrameOptions", "Crop", "Size"]


class Crop(BaseModel):
    """
    A rectangle in full-resolution display pixels measured from the top-left corner of the source. Apply the crop before resizing.
    """

    height: int

    width: int

    x: int

    y: int


class Size(BaseModel):
    """The output frame dimensions in pixels after cropping."""

    height: int

    width: int


class BetaResponseVideoFrameOptions(BaseModel):
    """Frame sampling, resizing, and crop options for a video read."""

    fps: float
    """The requested frame sampling rate in frames per second."""

    crop: Optional[Crop] = None
    """
    A rectangle in full-resolution display pixels measured from the top-left corner
    of the source. Apply the crop before resizing.
    """

    size: Optional[Size] = None
    """The output frame dimensions in pixels after cropping."""
