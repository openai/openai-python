# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

from .beta_tool_reference_param import BetaToolReferenceParam

__all__ = ["BetaToolReferenceEntryParam"]


class BetaToolReferenceEntryParam(TypedDict, total=False):
    reference: Required[BetaToolReferenceParam]
