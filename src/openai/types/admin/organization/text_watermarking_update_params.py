# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import TypedDict

from ...._types import SequenceNotStr

__all__ = ["TextWatermarkingUpdateParams"]


class TextWatermarkingUpdateParams(TypedDict, total=False):
    enabled_model_ids: SequenceNotStr[str]
    """Replace the selected model IDs.

    An empty list disables watermarking. Accepts at most 100 distinct model IDs;
    duplicates are ignored.
    """
