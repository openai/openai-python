# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Literal, TypedDict

__all__ = ["ModelListParams"]


class ModelListParams(TypedDict, total=False):
    after: str
    """Pass the previous page's last_id to continue when has_more is true.

    Each request uses the current catalog and permissions. If the model is no longer
    visible, the request returns a 400 error. Omit after to restart from the
    beginning.
    """

    limit: int
    """Maximum number of models to return. Defaults to 10,000."""

    order: Literal["asc", "desc"]
    """Sort by creation time.

    Use `desc` for newest first (the default) or `asc` for oldest first. Exact ties
    are ordered by model ID in the same direction. Keep the same order when
    continuing.
    """
