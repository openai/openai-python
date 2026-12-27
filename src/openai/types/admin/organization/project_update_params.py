# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Optional
from typing_extensions import Literal, TypedDict

__all__ = ["ProjectUpdateParams", "ProjectUpdateParamsWithAccessPrograms", "AccessPrograms"]


class ProjectUpdateParams(TypedDict, total=False):
    external_key_id: Optional[str]
    """External key ID to associate with the project."""

    geography: Optional[str]
    """
    Geography for the project. Deprecated: use `residency` when creating a project
    to configure data residency. This field is retained for backward compatibility.
    """

    name: Optional[str]
    """The updated name of the project, this name appears in reports."""


class ProjectUpdateParamsWithAccessPrograms(TypedDict, total=False):
    access_programs: AccessPrograms
    """Access settings for an existing project.

    Omit this field to keep the current settings. Send changes to `external_key_id`
    in a separate request.
    """

    geography: Optional[str]
    """
    Geography for the project. Deprecated: use `residency` when creating a project
    to configure data residency. This field is retained for backward compatibility.
    """

    name: Optional[str]
    """The updated name of the project, this name appears in reports."""


class AccessPrograms(TypedDict, total=False):
    """Access settings for an existing project.

    Omit this field to keep the current settings. Send changes to `external_key_id` in a separate request.
    """

    cyber: Literal["standard", "daybreak_blue"]
    """Use `standard` or `daybreak_blue` to disable or enable Daybreak Blue.

    The API rejects `daybreak_red` and changes to Cyber access on Red projects. Log
    into the dashboard using SSO or phishing-resistant MFA to change Daybreak Red
    access.
    """
