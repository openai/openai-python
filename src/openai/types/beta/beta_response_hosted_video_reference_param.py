# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseHostedVideoReferenceParam"]


class BetaResponseHostedVideoReferenceParam(TypedDict, total=False):
    """An uploaded video the server reads through the Files API."""

    execution: Required[Literal["server"]]

    file_id: Required[str]
    """The ID of the uploaded video file, 1 to 64 UTF-8 bytes."""

    type: Required[Literal["input_video_reference"]]
