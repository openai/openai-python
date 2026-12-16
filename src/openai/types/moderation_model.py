# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal, TypeAlias

__all__ = ["ModerationModel"]

ModerationModel: TypeAlias = Literal[
    "omni-moderation-latest", "omni-moderation-2024-09-26", "text-moderation-latest", "text-moderation-stable"
]
"""Deprecated values:

- "text-moderation-latest", "text-moderation-stable": Announced shutdown date:
  2025-10-27. See https://developers.openai.com/api/docs/deprecations for
  details and recommended replacements.
"""
