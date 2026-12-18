# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaHostedToolReference"]


class BetaHostedToolReference(BaseModel):
    type: Literal[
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
