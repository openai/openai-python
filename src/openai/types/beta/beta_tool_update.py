# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .beta_replace_tool_update import BetaReplaceToolUpdate
from .beta_incremental_tool_update import BetaIncrementalToolUpdate

__all__ = ["BetaToolUpdate"]

BetaToolUpdate: TypeAlias = Union[BetaReplaceToolUpdate, BetaIncrementalToolUpdate]
