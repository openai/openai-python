# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaHostedToolReferenceParam"]


class BetaHostedToolReferenceParam(TypedDict, total=False):
    type: Required[
        Literal[
            "code_interpreter",
            "programmatic_tool_calling",
            "clock",
            "tool_search",
            "file_search",
            "web_search",
            "web_search_preview",
            "web_search_preview_2025_03_11",
            "web_search_2025_08_26",
            "image_generation",
            "computer",
            "computer_use_preview",
            "shell",
            "apply_patch",
        ]
    ]
