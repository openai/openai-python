# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from ..._models import BaseModel
from .beta_tool_reference import BetaToolReference

__all__ = ["BetaToolReferenceEntry"]


class BetaToolReferenceEntry(BaseModel):
    reference: BetaToolReference
