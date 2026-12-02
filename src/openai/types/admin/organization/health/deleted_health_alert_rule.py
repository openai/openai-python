# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing_extensions import Literal

from ....._models import BaseModel

__all__ = ["DeletedHealthAlertRule"]


class DeletedHealthAlertRule(BaseModel):
    id: str

    deleted: bool

    object: Literal["health.alert_rule.deleted"]
