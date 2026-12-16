# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal, TypeAlias

__all__ = ["ImageModel"]

ImageModel: TypeAlias = Literal[
    "gpt-image-1.5",
    "gpt-image-2",
    "gpt-image-2-2026-04-21",
    "gpt-image-2.5-sunburst",
    "gpt-image-2.5-sunburst-2026-09-08",
    "gpt-image-2.5-flare",
    "gpt-image-2.5-flare-2026-09-08",
    "gpt-image-2.6-sunburst",
    "gpt-image-2.6-flare",
    "gpt-image-1",
    "gpt-image-1-mini",
    "chatgpt-image-latest",
    "dall-e-2",
    "dall-e-3",
]
"""Deprecated values:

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
