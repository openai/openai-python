# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaFunctionToolReference"]


class BetaFunctionToolReference(BaseModel):
    name: str

    type: Literal["function"]

    namespace: Optional[str] = None
