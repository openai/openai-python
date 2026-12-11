# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["ClockTool"]


class ClockTool(BaseModel):
    type: Literal["clock"]
    """The tool type. Always `clock`."""
