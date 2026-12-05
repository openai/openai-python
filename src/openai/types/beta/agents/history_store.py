# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Dict, Optional

from ...._models import BaseModel

__all__ = ["HistoryStore"]


class HistoryStore(BaseModel):
    id: str

    created_at: int

    metadata: Optional[Dict[str, str]] = None

    name: Optional[str] = None
