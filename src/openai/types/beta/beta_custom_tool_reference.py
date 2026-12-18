# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaCustomToolReference"]


class BetaCustomToolReference(BaseModel):
    name: str

    type: Literal["custom"]

    namespace: Optional[str] = None
