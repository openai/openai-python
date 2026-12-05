# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from ....._models import BaseModel

__all__ = ["MemoryNoteMetadata"]


class MemoryNoteMetadata(BaseModel):
    id: str

    created_at: int

    path: str

    revision: int

    updated_at: int
