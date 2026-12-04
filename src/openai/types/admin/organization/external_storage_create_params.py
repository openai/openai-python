# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union
from typing_extensions import Literal, Required, TypeAlias, TypedDict

__all__ = [
    "ExternalStorageCreateParams",
    "Provider",
    "ProviderAws",
    "ProviderAzure",
    "ProviderGcp",
    "ProviderOci",
    "ProviderCustomEndpoint",
]


class ExternalStorageCreateParams(TypedDict, total=False):
    project_id: Required[str]

    provider: Required[Provider]


class ProviderAws(TypedDict, total=False):
    bucket: Required[str]

    role_arn: Required[str]

    type: Required[Literal["aws"]]


class ProviderAzure(TypedDict, total=False):
    account_name: Required[str]

    container: Required[str]

    resource_group: Required[str]

    subscription_id: Required[str]

    tenant_id: Required[str]

    type: Required[Literal["azure"]]


class ProviderGcp(TypedDict, total=False):
    bucket: Required[str]

    type: Required[Literal["gcp"]]

    workload_identity_pool_id: Required[str]

    workload_identity_project_number: Required[str]

    workload_identity_provider_id: Required[str]


class ProviderOci(TypedDict, total=False):
    bucket: Required[str]

    region: Required[str]

    tenancy_ocid: Required[str]

    type: Required[Literal["oci"]]


class ProviderCustomEndpoint(TypedDict, total=False):
    endpoint_url: Required[str]
    """The base URL for your storage endpoint.

    Use an absolute `https://` URL of up to 2,048 characters without credentials, a
    query string, or a fragment.
    """

    type: Required[Literal["custom_endpoint"]]

    geography: str
    """Required for a global project.

    Defaults to the assigned geography for a regional project and must match it when
    supplied.
    """


Provider: TypeAlias = Union[ProviderAws, ProviderAzure, ProviderGcp, ProviderOci, ProviderCustomEndpoint]
