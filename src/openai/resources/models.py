# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Any, Callable, Awaitable, cast
from collections.abc import Generator
from typing_extensions import Self, Literal, ParamSpec, overload, override

import httpx2

from .. import _legacy_response
from ..types import model_list_params
from .._types import Body, Omit, Query, Headers, NotGiven, RequestOptions, omit, not_given
from .._utils import path_template, maybe_transform
from .._compat import cached_property
from .._models import FinalRequestOptions
from .._resource import SyncAPIResource, AsyncAPIResource
from .._response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from ..pagination import SyncPage, AsyncPage, SyncConversationCursorPage, AsyncConversationCursorPage
from ..types.model import Model
from .._base_client import PageInfo, AsyncPaginator, make_request_options
from ..types.model_deleted import ModelDeleted

__all__ = ["Models", "AsyncModels"]


class SyncModelsPage(SyncConversationCursorPage[Model], SyncPage[Model]):
    first_id: str | None = None

    @overload
    def next_page_info(self, *, include_cursor: bool) -> PageInfo | None:
        pass

    @overload
    def next_page_info(self) -> None:
        pass

    @override
    def next_page_info(self, *, include_cursor: bool = False) -> PageInfo | None:
        """Pass include_cursor=True to inspect the next request without fetching it.

        The no-argument call preserves the original SyncPage return type.
        """
        if not include_cursor or self.has_more is False or not self.data:
            return None
        return super().next_page_info()

    @override
    def has_next_page(self) -> bool:
        return self.next_page_info(include_cursor=True) is not None

    @override
    def get_next_page(self) -> Self:
        info = self.next_page_info(include_cursor=True)
        if info is None:
            return super().get_next_page()
        page = self._client._request_api_list(self._model, page=type(self), options=self._info_to_options(info))
        if page.has_more is None:
            raise RuntimeError("Models pagination became unavailable during continuation. Restart the listing.")
        return page


class AsyncModelsPage(AsyncConversationCursorPage[Model], AsyncPage[Model]):
    first_id: str | None = None

    @overload
    def next_page_info(self, *, include_cursor: bool) -> PageInfo | None:
        pass

    @overload
    def next_page_info(self) -> None:
        pass

    @override
    def next_page_info(self, *, include_cursor: bool = False) -> PageInfo | None:
        """Pass include_cursor=True to inspect the next request without fetching it.

        The no-argument call preserves the original AsyncPage return type.
        """
        if not include_cursor or self.has_more is False or not self.data:
            return None
        return super().next_page_info()

    @override
    def has_next_page(self) -> bool:
        return self.next_page_info(include_cursor=True) is not None

    @override
    async def get_next_page(self) -> Self:
        info = self.next_page_info(include_cursor=True)
        if info is None:
            return await super().get_next_page()
        page = await self._client._request_api_list(self._model, page=type(self), options=self._info_to_options(info))
        if page.has_more is None:
            raise RuntimeError("Models pagination became unavailable during continuation. Restart the listing.")
        return page


class AsyncModelsPaginator(AsyncPaginator[Model, AsyncPage[Model]]):
    @override
    def __await__(self) -> Generator[Any, None, AsyncModelsPage]:
        return cast("Generator[Any, None, AsyncModelsPage]", super().__await__())


_ModelsListParams = ParamSpec("_ModelsListParams")


# Raw and streaming response types keep the released invariant page parameters.
def _sync_models_list(
    method: Callable[_ModelsListParams, SyncModelsPage],
) -> Callable[_ModelsListParams, SyncPage[Model]]:
    return method


def _async_models_list(
    method: Callable[_ModelsListParams, AsyncModelsPaginator],
) -> Callable[_ModelsListParams, Awaitable[AsyncPage[Model]]]:
    return method


class Models(SyncAPIResource):
    """List and describe the various models available in the API."""

    @cached_property
    def with_raw_response(self) -> ModelsWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return ModelsWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> ModelsWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return ModelsWithStreamingResponse(self)

    def retrieve(
        self,
        model: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> Model:
        """
        Retrieves a model instance, providing basic information about the model such as
        the owner and permissioning.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not model:
            raise ValueError(f"Expected a non-empty value for `model` but received {model!r}")
        return self._get(
            path_template("/models/{model}", model=model),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=Model,
        )

    def list(
        self,
        *,
        after: str | Omit = omit,
        limit: int | Omit = omit,
        order: Literal["asc", "desc"] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> SyncModelsPage:
        """
        Lists the models available to your organization.

        Args:
          after: Pass the previous page's last_id to continue when has_more is true. Each request
              uses the current catalog and permissions. If the model is no longer visible, the
              request returns a 400 error. Omit after to restart from the beginning.

          limit: Maximum number of models to return. Defaults to 10,000.

          order: Sort by creation time. Use `desc` for newest first (the default) or `asc` for
              oldest first. Exact ties are ordered by model ID in the same direction. Keep the
              same order when continuing.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        return self._get_api_list(
            "/models",
            page=SyncModelsPage,
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "after": after,
                        "limit": limit,
                        "order": order,
                    },
                    model_list_params.ModelListParams,
                ),
                security={"bearer_auth": True},
            ),
            model=Model,
        )

    def delete(
        self,
        model: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> ModelDeleted:
        """Delete a fine-tuned model.

        You must have the Owner role in your organization to
        delete a model.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not model:
            raise ValueError(f"Expected a non-empty value for `model` but received {model!r}")
        return self._delete(
            path_template("/models/{model}", model=model),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=ModelDeleted,
        )


class AsyncModels(AsyncAPIResource):
    """List and describe the various models available in the API."""

    def _get_models_api_list(
        self, path: str, *, page: type[AsyncModelsPage], model: type[Model], options: RequestOptions
    ) -> AsyncModelsPaginator:
        return AsyncModelsPaginator(
            client=self._client,
            options=FinalRequestOptions.construct(method="get", url=path, **options),
            page_cls=page,
            model=model,
        )

    @cached_property
    def with_raw_response(self) -> AsyncModelsWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncModelsWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncModelsWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncModelsWithStreamingResponse(self)

    async def retrieve(
        self,
        model: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> Model:
        """
        Retrieves a model instance, providing basic information about the model such as
        the owner and permissioning.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not model:
            raise ValueError(f"Expected a non-empty value for `model` but received {model!r}")
        return await self._get(
            path_template("/models/{model}", model=model),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=Model,
        )

    def list(
        self,
        *,
        after: str | Omit = omit,
        limit: int | Omit = omit,
        order: Literal["asc", "desc"] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AsyncModelsPaginator:
        """
        Lists the models available to your organization.

        Args:
          after: Pass the previous page's last_id to continue when has_more is true. Each request
              uses the current catalog and permissions. If the model is no longer visible, the
              request returns a 400 error. Omit after to restart from the beginning.

          limit: Maximum number of models to return. Defaults to 10,000.

          order: Sort by creation time. Use `desc` for newest first (the default) or `asc` for
              oldest first. Exact ties are ordered by model ID in the same direction. Keep the
              same order when continuing.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        return self._get_models_api_list(
            "/models",
            page=AsyncModelsPage,
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "after": after,
                        "limit": limit,
                        "order": order,
                    },
                    model_list_params.ModelListParams,
                ),
                security={"bearer_auth": True},
            ),
            model=Model,
        )

    async def delete(
        self,
        model: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> ModelDeleted:
        """Delete a fine-tuned model.

        You must have the Owner role in your organization to
        delete a model.

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not model:
            raise ValueError(f"Expected a non-empty value for `model` but received {model!r}")
        return await self._delete(
            path_template("/models/{model}", model=model),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=ModelDeleted,
        )


class ModelsWithRawResponse:
    def __init__(self, models: Models) -> None:
        self._models = models

        self.retrieve = _legacy_response.to_raw_response_wrapper(
            models.retrieve,
        )
        self.list = _legacy_response.to_raw_response_wrapper(
            _sync_models_list(models.list),
        )
        self.delete = _legacy_response.to_raw_response_wrapper(
            models.delete,
        )


class AsyncModelsWithRawResponse:
    def __init__(self, models: AsyncModels) -> None:
        self._models = models

        self.retrieve = _legacy_response.async_to_raw_response_wrapper(
            models.retrieve,
        )
        self.list = _legacy_response.async_to_raw_response_wrapper(
            _async_models_list(models.list),
        )
        self.delete = _legacy_response.async_to_raw_response_wrapper(
            models.delete,
        )


class ModelsWithStreamingResponse:
    def __init__(self, models: Models) -> None:
        self._models = models

        self.retrieve = to_streamed_response_wrapper(
            models.retrieve,
        )
        self.list = to_streamed_response_wrapper(
            _sync_models_list(models.list),
        )
        self.delete = to_streamed_response_wrapper(
            models.delete,
        )


class AsyncModelsWithStreamingResponse:
    def __init__(self, models: AsyncModels) -> None:
        self._models = models

        self.retrieve = async_to_streamed_response_wrapper(
            models.retrieve,
        )
        self.list = async_to_streamed_response_wrapper(
            _async_models_list(models.list),
        )
        self.delete = async_to_streamed_response_wrapper(
            models.delete,
        )
