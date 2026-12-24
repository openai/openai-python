# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ..._models import BaseModel

__all__ = ["OrganizationProfile"]


class OrganizationProfile(BaseModel):
    id: str
    """The public organization ID."""

    created_at: int

    description: Optional[str] = None

    name: Optional[str] = None
    """The organization slug."""

    object: Literal["organization"]

    personal: bool

    title: Optional[str] = None
    """The organization display name."""
