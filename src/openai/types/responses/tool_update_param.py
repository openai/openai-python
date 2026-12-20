# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import TypeAlias

from .replace_tool_update_param import ReplaceToolUpdateParam
from .incremental_tool_update_param import IncrementalToolUpdateParam

__all__ = ["ToolUpdateParam"]

ToolUpdateParam: TypeAlias = Union[ReplaceToolUpdateParam, IncrementalToolUpdateParam]
