# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseClientVideoReferenceParam"]


class BetaResponseClientVideoReferenceParam(TypedDict, total=False):
    """A video the client reads locally."""

    execution: Required[Literal["client"]]

    type: Required[Literal["input_video_reference"]]

    video_id: Required[str]
    """The client video ID, 1 to 64 UTF-8 bytes."""
