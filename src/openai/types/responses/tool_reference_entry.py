# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from ..._models import BaseModel
from .tool_reference import ToolReference

__all__ = ["ToolReferenceEntry"]


class ToolReferenceEntry(BaseModel):
    reference: ToolReference
