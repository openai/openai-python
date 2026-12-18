# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Union
from typing_extensions import TypeAlias

from .replace_tool_update import ReplaceToolUpdate
from .incremental_tool_update import IncrementalToolUpdate

__all__ = ["ToolUpdate"]

ToolUpdate: TypeAlias = Union[ReplaceToolUpdate, IncrementalToolUpdate]
