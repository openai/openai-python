# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

__all__ = ["NoteDeleteParams"]


class NoteDeleteParams(TypedDict, total=False):
    store_id: Required[str]

    expected_revision: Required[int]
