# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Iterable
from typing_extensions import Required, TypedDict

from .._types import SequenceNotStr
from .moderation_model import ModerationModel
from .moderation_multi_modal_input_param import ModerationMultiModalInputParam

__all__ = ["ModerationCreateParams"]


class ModerationCreateParams(TypedDict, total=False):
    input: Required[Union[str, SequenceNotStr[str], Iterable[ModerationMultiModalInputParam]]]
    """Input (or inputs) to classify.

    Can be a single string, an array of strings, or an array of multi-modal input
    objects similar to other models.
    """

    model: Union[str, ModerationModel]
    """
    Use `omni-moderation-latest` for
    [text and image moderation](https://developers.openai.com/api/docs/guides/moderation).

    Deprecated values:

    - "text-moderation-latest", "text-moderation-stable": Announced shutdown date:
      2025-10-27. See https://developers.openai.com/api/docs/deprecations for
      details and recommended replacements.
    """
