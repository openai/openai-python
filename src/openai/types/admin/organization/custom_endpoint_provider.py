# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import Optional
from typing_extensions import Literal

from pydantic import Field as FieldInfo

from ...._models import BaseModel

__all__ = ["CustomEndpointProvider"]


class CustomEndpointProvider(BaseModel):
    endpoint_url: str

    signing_secret_hint: str

    type: Literal["custom_endpoint"]

    signing_secret: Optional[str] = FieldInfo(default=None, repr=False)
    """Returned only when creating a custom endpoint.

    Save it when you create the endpoint.
    """
