# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List
from typing_extensions import Literal

from ....._models import BaseModel

__all__ = ["ProjectTextWatermarking"]


class ProjectTextWatermarking(BaseModel):
    enabled_model_ids: List[str]

    object: Literal["project.text_watermarking"]

    source: Literal["organization_default", "project_override"]
