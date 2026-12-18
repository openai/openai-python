# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .beta_replace_tool_update_param import BetaReplaceToolUpdateParam
from .beta_incremental_tool_update_param import BetaIncrementalToolUpdateParam

__all__ = ["BetaToolUpdateParam"]

BetaToolUpdateParam: TypeAlias = Union[BetaReplaceToolUpdateParam, BetaIncrementalToolUpdateParam]
