# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaCustomToolReferenceParam"]


class BetaCustomToolReferenceParam(TypedDict, total=False):
    name: Required[str]

    type: Required[Literal["custom"]]

    namespace: str
