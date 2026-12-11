# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List
from typing_extensions import Literal

from ...._models import BaseModel

__all__ = ["OrganizationTextWatermarking"]


class OrganizationTextWatermarking(BaseModel):
    enabled_model_ids: List[str]

    object: Literal["organization.text_watermarking"]
