# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from ...._models import BaseModel
from .project_residency import ProjectResidency

__all__ = ["Project", "AccessPrograms"]


class AccessPrograms(BaseModel):
    """The project's saved access settings.

    For the default project and projects where the organization manages Daybreak access, `cyber` is read-only and returns `organization_managed`.
    """

    cyber: Literal["standard", "daybreak_blue", "daybreak_red", "organization_managed"]
    """
    Saved project Cyber access, or organization_managed when the organization
    manages access.
    """


class Project(BaseModel):
    """Represents an individual project."""

    id: str
    """The identifier, which can be referenced in API endpoints"""

    created_at: int
    """The Unix timestamp (in seconds) of when the project was created."""

    object: Literal["organization.project"]
    """The object type, which is always `organization.project`"""

    access_programs: Optional[AccessPrograms] = None
    """The project's saved access settings.

    For the default project and projects where the organization manages Daybreak
    access, `cyber` is read-only and returns `organization_managed`.
    """

    archived_at: Optional[int] = None
    """The Unix timestamp (in seconds) of when the project was archived or `null`."""

    external_key_id: Optional[str] = None
    """The external key associated with the project."""

    name: Optional[str] = None
    """The name of the project. This appears in reporting."""

    residency: Optional[ProjectResidency] = None
    """The residency configuration for the project."""

    status: Optional[str] = None
    """`active` or `archived`"""
