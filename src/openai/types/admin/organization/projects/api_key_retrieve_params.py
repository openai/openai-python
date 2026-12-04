# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing_extensions import Required, TypedDict

__all__ = ["APIKeyRetrieveParams"]


class APIKeyRetrieveParams(TypedDict, total=False):
    project_id: Required[str]

    include_disabled: bool
    """
    Allow retrieval of disabled or revoked keys with retained owner and redacted
    metadata. Also returns active keys whose owners have lost project access; their
    `owner_project_access` is `inactive`. Defaults to `false`, preserving existing
    not-found responses.
    """
