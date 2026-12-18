# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["BetaNamespaceToolReference"]


class BetaNamespaceToolReference(BaseModel):
    name: str

    type: Literal["namespace"]
