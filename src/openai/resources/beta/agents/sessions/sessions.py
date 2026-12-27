# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Dict, Union, Mapping, Iterable, Optional
from typing_extensions import Literal, overload

import httpx2

from ..... import _legacy_response
from .items import (
    Items,
    AsyncItems,
    ItemsWithRawResponse,
    AsyncItemsWithRawResponse,
    ItemsWithStreamingResponse,
    AsyncItemsWithStreamingResponse,
)
from .events import (
    Events,
    AsyncEvents,
    EventsWithRawResponse,
    AsyncEventsWithRawResponse,
    EventsWithStreamingResponse,
    AsyncEventsWithStreamingResponse,
)
from .traces import (
    Traces,
    AsyncTraces,
    TracesWithRawResponse,
    AsyncTracesWithRawResponse,
    TracesWithStreamingResponse,
    AsyncTracesWithStreamingResponse,
)
from .artifacts import (
    Artifacts,
    AsyncArtifacts,
    ArtifactsWithRawResponse,
    AsyncArtifactsWithRawResponse,
    ArtifactsWithStreamingResponse,
    AsyncArtifactsWithStreamingResponse,
)
from ....._types import Body, Omit, Query, Headers, NotGiven, SequenceNotStr, omit, not_given
from ....._utils import path_template, maybe_transform, async_maybe_transform
from ....._compat import cached_property
from .turns.turns import (
    Turns,
    AsyncTurns,
    TurnsWithRawResponse,
    AsyncTurnsWithRawResponse,
    TurnsWithStreamingResponse,
    AsyncTurnsWithStreamingResponse,
)
from ....._resource import SyncAPIResource, AsyncAPIResource
from ....._response import to_streamed_response_wrapper, async_to_streamed_response_wrapper
from .....pagination import SyncCursorPage, AsyncCursorPage
from .....types.beta import AgentSessionExpirationParam
from ....._base_client import AsyncPaginator, make_request_options
from .....lib.beta.agents import AgentSessionEventStream, AsyncAgentSessionEventStream
from .outcome_evaluations import (
    OutcomeEvaluations,
    AsyncOutcomeEvaluations,
    OutcomeEvaluationsWithRawResponse,
    AsyncOutcomeEvaluationsWithRawResponse,
    OutcomeEvaluationsWithStreamingResponse,
    AsyncOutcomeEvaluationsWithStreamingResponse,
)
from .subagents.subagents import (
    Subagents,
    AsyncSubagents,
    SubagentsWithRawResponse,
    AsyncSubagentsWithRawResponse,
    SubagentsWithStreamingResponse,
    AsyncSubagentsWithStreamingResponse,
)
from .....types.beta.agents import session_list_params, session_create_params, session_update_params
from .....lib.streaming.agents import ToolHandler, AsyncToolHandler, AgentSessionStream, AsyncAgentSessionStream
from .....lib.beta.agents._create import prepare_session_create, prepare_async_session_create
from .....lib.beta.agents._result import OutputT
from .....types.beta.agent_session import AgentSession
from .....lib.beta.agents._tool_error import ToolErrorHandler, AsyncToolErrorHandler
from .....types.beta.environment_param import EnvironmentParam
from .....types.beta.agent_session_deleted import AgentSessionDeleted
from .....types.beta.agent_session_input_param import AgentSessionInputParam
from .....types.beta.agent_session_input_message_param import AgentSessionInputMessageParam

__all__ = ["Sessions", "AsyncSessions"]


class Sessions(SyncAPIResource):
    def stream(
        self,
        session_id: str,
        *,
        input: str | Iterable[AgentSessionInputMessageParam],
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, ToolHandler] | None = None,
        on_tool_error: ToolErrorHandler | None = None,
        idempotency_key: str | Omit = omit,
        extra_headers: Headers | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSessionStream[OutputT]:
        """Stream one turn of an idle session, subscribing before submitting input.

        Use as a context manager. Only one caller may submit input to the session
        while this helper runs. Optional tool handlers receive an arguments dict;
        their results are submitted automatically. Use on_tool_error alongside
        tool_handlers to log or monitor local argument, handler, and output failures.
        The callback does not receive API or stream errors. Ordinary observer
        exceptions are ignored. See AgentSessionStream for details."""
        return AgentSessionStream(
            self,
            session_id,
            input=input,
            output_type=output_type,
            tool_handlers=tool_handlers,
            on_tool_error=on_tool_error,
            idempotency_key=idempotency_key,
            extra_headers=extra_headers,
            timeout=timeout,
        )

    @cached_property
    def subagents(self) -> Subagents:
        return Subagents(self._client)

    @cached_property
    def artifacts(self) -> Artifacts:
        return Artifacts(self._client)

    @cached_property
    def items(self) -> Items:
        return Items(self._client)

    @cached_property
    def outcome_evaluations(self) -> OutcomeEvaluations:
        return OutcomeEvaluations(self._client)

    @cached_property
    def events(self) -> Events:
        return Events(self._client)

    @cached_property
    def traces(self) -> Traces:
        return Traces(self._client)

    @cached_property
    def turns(self) -> Turns:
        return Turns(self._client)

    @cached_property
    def with_raw_response(self) -> SessionsWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return SessionsWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> SessionsWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return SessionsWithStreamingResponse(self)

    @overload
    def create(
        self,
        *,
        environment: EnvironmentParam | Omit = omit,
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, ToolHandler] | None = None,
        access_programs: session_create_params.AccessPrograms | Omit = omit,
        agent: session_create_params.Agent | Omit = omit,
        agent_id: str | Omit = omit,
        events: Optional[Iterable[AgentSessionInputParam]] | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        input: Union[
            str,
            Iterable[
                Union[
                    session_create_params.InputUnionMember1SessionMessageParamUser,
                    session_create_params.InputUnionMember1SessionMessageParamDeveloper,
                    session_create_params.InputUnionMember1SessionMessageParamAssistant,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCall,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCallOutput,
                    AgentSessionInputMessageParam,
                ]
            ],
            None,
        ]
        | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_create_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_create_params.SpendControl] | Omit = omit,
        stream: Literal[False] | Omit = omit,
        stream_options: session_create_params.StreamOptions | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession: ...

    @overload
    def create(
        self,
        *,
        environment: EnvironmentParam | Omit = omit,
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, ToolHandler] | None = None,
        stream: Literal[True],
        access_programs: session_create_params.AccessPrograms | Omit = omit,
        agent: session_create_params.Agent | Omit = omit,
        agent_id: str | Omit = omit,
        events: Optional[Iterable[AgentSessionInputParam]] | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        input: Union[
            str,
            Iterable[
                Union[
                    session_create_params.InputUnionMember1SessionMessageParamUser,
                    session_create_params.InputUnionMember1SessionMessageParamDeveloper,
                    session_create_params.InputUnionMember1SessionMessageParamAssistant,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCall,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCallOutput,
                    AgentSessionInputMessageParam,
                ]
            ],
            None,
        ]
        | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_create_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_create_params.SpendControl] | Omit = omit,
        stream_options: session_create_params.StreamOptions | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSessionEventStream[OutputT]: ...

    @overload
    def create(
        self,
        *,
        environment: EnvironmentParam | Omit = omit,
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, ToolHandler] | None = None,
        stream: bool,
        access_programs: session_create_params.AccessPrograms | Omit = omit,
        agent: session_create_params.Agent | Omit = omit,
        agent_id: str | Omit = omit,
        events: Optional[Iterable[AgentSessionInputParam]] | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        input: Union[
            str,
            Iterable[
                Union[
                    session_create_params.InputUnionMember1SessionMessageParamUser,
                    session_create_params.InputUnionMember1SessionMessageParamDeveloper,
                    session_create_params.InputUnionMember1SessionMessageParamAssistant,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCall,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCallOutput,
                    AgentSessionInputMessageParam,
                ]
            ],
            None,
        ]
        | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_create_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_create_params.SpendControl] | Omit = omit,
        stream_options: session_create_params.StreamOptions | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession | AgentSessionEventStream[OutputT]: ...

    def create(
        self,
        *,
        environment: EnvironmentParam | Omit = omit,
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, ToolHandler] | None = None,
        access_programs: session_create_params.AccessPrograms | Omit = omit,
        agent: session_create_params.Agent | Omit = omit,
        agent_id: str | Omit = omit,
        events: Optional[Iterable[AgentSessionInputParam]] | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        input: Union[
            str,
            Iterable[
                Union[
                    session_create_params.InputUnionMember1SessionMessageParamUser,
                    session_create_params.InputUnionMember1SessionMessageParamDeveloper,
                    session_create_params.InputUnionMember1SessionMessageParamAssistant,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCall,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCallOutput,
                    AgentSessionInputMessageParam,
                ]
            ],
            None,
        ]
        | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_create_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_create_params.SpendControl] | Omit = omit,
        stream: Literal[False] | Literal[True] | Omit = omit,
        stream_options: session_create_params.StreamOptions | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession | AgentSessionEventStream[OutputT]:
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        _runtime_context = prepare_session_create(
            self,
            {
                "stream": stream,
                "access_programs": access_programs,
                "agent": agent,
                "agent_id": agent_id,
                "environment": environment,
                "events": events,
                "expires_after": expires_after,
                "input": input,
                "metadata": metadata,
                "prompt_cache_options": prompt_cache_options,
                "review": review,
                "spend_control": spend_control,
                "stream_options": stream_options,
                "vault_ids": vault_ids,
            },
            output_type=output_type,
            tool_handlers=tool_handlers,
            stream=stream,
            extra_headers=extra_headers,
            timeout=timeout,
        )
        return self._post(
            "/agents/sessions",
            body=maybe_transform(
                _runtime_context.body,
                session_create_params.SessionCreateParamsStreaming
                if stream
                else session_create_params.SessionCreateParamsNonStreaming,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
                stream_mode="events",
                post_parser=_runtime_context.post_parser,
            ),
            cast_to=AgentSession,
            stream=stream or False,
            stream_cls=AgentSessionEventStream,
        )

    def retrieve(
        self,
        session_id: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession:
        """Retrieves the current state of a managed agent session.

        See
        [managing sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not session_id:
            raise ValueError(f"Expected a non-empty value for `session_id` but received {session_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get(
            path_template("/agents/sessions/{session_id}", session_id=session_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=AgentSession,
        )

    def update(
        self,
        session_id: str,
        *,
        access_programs: Optional[session_update_params.AccessPrograms] | Omit = omit,
        agent: session_update_params.Agent | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_update_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_update_params.SpendControl] | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession:
        """
        Updates session tools, vaults, metadata, model, reasoning effort, service tier,
        or the default prompt cache lifetime. Model settings apply to subsequent turns.
        Omitted fields are unchanged. See
        [managing sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

        Args:
          access_programs: Cyber program for subsequent turns. Send null to restore the model default.

          agent: Agent settings to update on this session. Omitted fields stay unchanged.

          expires_after: Inactivity timeout. Send null to disable expiration. If session expiration is
              unavailable, omit this field. Even null is rejected.

          metadata: Replaces all metadata. Omit to leave unchanged, or pass null or {} to clear it.
              Up to 16 string key-value pairs, with keys up to 64 and values up to 512
              characters.

          prompt_cache_options: Default prompt cache lifetime for future turns. Send null to clear the session
              default.

          review: Default action review for new root turns. Existing turns and their subagents
              keep their review mode.

              - `none` - Keep the existing execution behavior without automatic action review.
              - `auto_review` - Review eligible actions automatically. Deny manual approval
                fallbacks.

          spend_control: Omit to retain the limit; null or a null limit removes it without resetting
              spend.

          vault_ids: Replaces the session's referenced vaults. Omit to retain them; null or [] clears
              them.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not session_id:
            raise ValueError(f"Expected a non-empty value for `session_id` but received {session_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._post(
            path_template("/agents/sessions/{session_id}", session_id=session_id),
            body=maybe_transform(
                {
                    "access_programs": access_programs,
                    "agent": agent,
                    "expires_after": expires_after,
                    "metadata": metadata,
                    "prompt_cache_options": prompt_cache_options,
                    "review": review,
                    "spend_control": spend_control,
                    "vault_ids": vault_ids,
                },
                session_update_params.SessionUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=AgentSession,
        )

    def list(
        self,
        *,
        after: str | Omit = omit,
        agent_id: str | Omit = omit,
        fleet_id: str | Omit = omit,
        limit: int | Omit = omit,
        metadata: Dict[str, str] | Omit = omit,
        order: Literal["asc", "desc"] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> SyncCursorPage[AgentSession]:
        """
        Lists managed agent sessions using ID-based pagination and the requested sort
        order. See
        [managing sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

        Args:
          after: Return resources after this resource ID in the selected order.

          agent_id: Only return sessions whose root agent has this ID. Omit to return sessions for
              all agents.

          fleet_id: Retained for compatibility with earlier Python clients.

          limit: The maximum number of resources to return, between 1 and 100. Defaults to 20.

          metadata: Exact string matches supplied as `metadata[key]=value`. All supplied pairs must
              match. Up to 16 pairs, with keys from 1 to 64 characters and values up to 512
              characters. New sessions and metadata updates may take time to appear in
              filtered results.

          order: The order in which resources are returned. Defaults to `desc`.

              - `asc` - Returns resources in ascending order.
              - `desc` - Returns resources in descending order.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get_api_list(
            "/agents/sessions",
            page=SyncCursorPage[AgentSession],
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "after": after,
                        "agent_id": agent_id,
                        "fleet_id": fleet_id,
                        "limit": limit,
                        "metadata": metadata,
                        "order": order,
                    },
                    session_list_params.SessionListParams,
                ),
                security={"bearer_auth": True},
            ),
            model=AgentSession,
        )

    def delete(
        self,
        session_id: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSessionDeleted:
        """
        Removes a managed agent session from the public API and returns a deletion
        confirmation. If backend execution has ended, deletion can cancel a still-open
        public turn and abandon unpublished outputs. Deletion may stop an active turn.
        If an active turn prevents deletion, cancel it or wait for it to finish, then
        retry. Physical cleanup may continue asynchronously. See
        [managing sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not session_id:
            raise ValueError(f"Expected a non-empty value for `session_id` but received {session_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._delete(
            path_template("/agents/sessions/{session_id}", session_id=session_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=AgentSessionDeleted,
        )


class AsyncSessions(AsyncAPIResource):
    def stream(
        self,
        session_id: str,
        *,
        input: str | Iterable[AgentSessionInputMessageParam],
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, AsyncToolHandler] | None = None,
        on_tool_error: AsyncToolErrorHandler | None = None,
        idempotency_key: str | Omit = omit,
        extra_headers: Headers | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AsyncAgentSessionStream[OutputT]:
        """Stream one turn of an idle session, subscribing before submitting input.

        Use as a context manager. Only one caller may submit input to the session
        while this helper runs. Optional tool handlers receive an arguments dict;
        their results are submitted automatically. Use on_tool_error alongside
        tool_handlers to log or monitor local argument, handler, and output failures.
        The callback does not receive API or stream errors. Ordinary observer
        exceptions are ignored. See AgentSessionStream for details."""
        return AsyncAgentSessionStream(
            self,
            session_id,
            input=input,
            output_type=output_type,
            tool_handlers=tool_handlers,
            on_tool_error=on_tool_error,
            idempotency_key=idempotency_key,
            extra_headers=extra_headers,
            timeout=timeout,
        )

    @cached_property
    def subagents(self) -> AsyncSubagents:
        return AsyncSubagents(self._client)

    @cached_property
    def artifacts(self) -> AsyncArtifacts:
        return AsyncArtifacts(self._client)

    @cached_property
    def items(self) -> AsyncItems:
        return AsyncItems(self._client)

    @cached_property
    def outcome_evaluations(self) -> AsyncOutcomeEvaluations:
        return AsyncOutcomeEvaluations(self._client)

    @cached_property
    def events(self) -> AsyncEvents:
        return AsyncEvents(self._client)

    @cached_property
    def traces(self) -> AsyncTraces:
        return AsyncTraces(self._client)

    @cached_property
    def turns(self) -> AsyncTurns:
        return AsyncTurns(self._client)

    @cached_property
    def with_raw_response(self) -> AsyncSessionsWithRawResponse:
        """
        This property can be used as a prefix for any HTTP method call to return
        the raw response object instead of the parsed content.

        For more information, see https://www.github.com/openai/openai-python#accessing-raw-response-data-eg-headers
        """
        return AsyncSessionsWithRawResponse(self)

    @cached_property
    def with_streaming_response(self) -> AsyncSessionsWithStreamingResponse:
        """
        An alternative to `.with_raw_response` that doesn't eagerly read the response body.

        For more information, see https://www.github.com/openai/openai-python#with_streaming_response
        """
        return AsyncSessionsWithStreamingResponse(self)

    @overload
    async def create(
        self,
        *,
        environment: EnvironmentParam | Omit = omit,
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, AsyncToolHandler] | None = None,
        access_programs: session_create_params.AccessPrograms | Omit = omit,
        agent: session_create_params.Agent | Omit = omit,
        agent_id: str | Omit = omit,
        events: Optional[Iterable[AgentSessionInputParam]] | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        input: Union[
            str,
            Iterable[
                Union[
                    session_create_params.InputUnionMember1SessionMessageParamUser,
                    session_create_params.InputUnionMember1SessionMessageParamDeveloper,
                    session_create_params.InputUnionMember1SessionMessageParamAssistant,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCall,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCallOutput,
                    AgentSessionInputMessageParam,
                ]
            ],
            None,
        ]
        | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_create_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_create_params.SpendControl] | Omit = omit,
        stream: Literal[False] | Omit = omit,
        stream_options: session_create_params.StreamOptions | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession: ...

    @overload
    async def create(
        self,
        *,
        environment: EnvironmentParam | Omit = omit,
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, AsyncToolHandler] | None = None,
        stream: Literal[True],
        access_programs: session_create_params.AccessPrograms | Omit = omit,
        agent: session_create_params.Agent | Omit = omit,
        agent_id: str | Omit = omit,
        events: Optional[Iterable[AgentSessionInputParam]] | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        input: Union[
            str,
            Iterable[
                Union[
                    session_create_params.InputUnionMember1SessionMessageParamUser,
                    session_create_params.InputUnionMember1SessionMessageParamDeveloper,
                    session_create_params.InputUnionMember1SessionMessageParamAssistant,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCall,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCallOutput,
                    AgentSessionInputMessageParam,
                ]
            ],
            None,
        ]
        | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_create_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_create_params.SpendControl] | Omit = omit,
        stream_options: session_create_params.StreamOptions | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AsyncAgentSessionEventStream[OutputT]: ...

    @overload
    async def create(
        self,
        *,
        environment: EnvironmentParam | Omit = omit,
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, AsyncToolHandler] | None = None,
        stream: bool,
        access_programs: session_create_params.AccessPrograms | Omit = omit,
        agent: session_create_params.Agent | Omit = omit,
        agent_id: str | Omit = omit,
        events: Optional[Iterable[AgentSessionInputParam]] | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        input: Union[
            str,
            Iterable[
                Union[
                    session_create_params.InputUnionMember1SessionMessageParamUser,
                    session_create_params.InputUnionMember1SessionMessageParamDeveloper,
                    session_create_params.InputUnionMember1SessionMessageParamAssistant,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCall,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCallOutput,
                    AgentSessionInputMessageParam,
                ]
            ],
            None,
        ]
        | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_create_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_create_params.SpendControl] | Omit = omit,
        stream_options: session_create_params.StreamOptions | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession | AsyncAgentSessionEventStream[OutputT]: ...

    async def create(
        self,
        *,
        environment: EnvironmentParam | Omit = omit,
        output_type: type[OutputT] | None = None,
        tool_handlers: Mapping[str, AsyncToolHandler] | None = None,
        access_programs: session_create_params.AccessPrograms | Omit = omit,
        agent: session_create_params.Agent | Omit = omit,
        agent_id: str | Omit = omit,
        events: Optional[Iterable[AgentSessionInputParam]] | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        input: Union[
            str,
            Iterable[
                Union[
                    session_create_params.InputUnionMember1SessionMessageParamUser,
                    session_create_params.InputUnionMember1SessionMessageParamDeveloper,
                    session_create_params.InputUnionMember1SessionMessageParamAssistant,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCall,
                    session_create_params.InputUnionMember1SessionFunctionParamFunctionCallOutput,
                    AgentSessionInputMessageParam,
                ]
            ],
            None,
        ]
        | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_create_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_create_params.SpendControl] | Omit = omit,
        stream: Literal[False] | Literal[True] | Omit = omit,
        stream_options: session_create_params.StreamOptions | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession | AsyncAgentSessionEventStream[OutputT]:
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        _runtime_context = prepare_async_session_create(
            self,
            {
                "stream": stream,
                "access_programs": access_programs,
                "agent": agent,
                "agent_id": agent_id,
                "environment": environment,
                "events": events,
                "expires_after": expires_after,
                "input": input,
                "metadata": metadata,
                "prompt_cache_options": prompt_cache_options,
                "review": review,
                "spend_control": spend_control,
                "stream_options": stream_options,
                "vault_ids": vault_ids,
            },
            output_type=output_type,
            tool_handlers=tool_handlers,
            stream=stream,
            extra_headers=extra_headers,
            timeout=timeout,
        )
        return await self._post(
            "/agents/sessions",
            body=await async_maybe_transform(
                _runtime_context.body,
                session_create_params.SessionCreateParamsStreaming
                if stream
                else session_create_params.SessionCreateParamsNonStreaming,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
                stream_mode="events",
                post_parser=_runtime_context.post_parser,
            ),
            cast_to=AgentSession,
            stream=stream or False,
            stream_cls=AsyncAgentSessionEventStream,
        )

    async def retrieve(
        self,
        session_id: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession:
        """Retrieves the current state of a managed agent session.

        See
        [managing sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not session_id:
            raise ValueError(f"Expected a non-empty value for `session_id` but received {session_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._get(
            path_template("/agents/sessions/{session_id}", session_id=session_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=AgentSession,
        )

    async def update(
        self,
        session_id: str,
        *,
        access_programs: Optional[session_update_params.AccessPrograms] | Omit = omit,
        agent: session_update_params.Agent | Omit = omit,
        expires_after: Optional[AgentSessionExpirationParam] | Omit = omit,
        metadata: Optional[Dict[str, str]] | Omit = omit,
        prompt_cache_options: Optional[session_update_params.PromptCacheOptions] | Omit = omit,
        review: Literal["none", "auto_review"] | Omit = omit,
        spend_control: Optional[session_update_params.SpendControl] | Omit = omit,
        vault_ids: Optional[SequenceNotStr[str]] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSession:
        """
        Updates session tools, vaults, metadata, model, reasoning effort, service tier,
        or the default prompt cache lifetime. Model settings apply to subsequent turns.
        Omitted fields are unchanged. See
        [managing sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

        Args:
          access_programs: Cyber program for subsequent turns. Send null to restore the model default.

          agent: Agent settings to update on this session. Omitted fields stay unchanged.

          expires_after: Inactivity timeout. Send null to disable expiration. If session expiration is
              unavailable, omit this field. Even null is rejected.

          metadata: Replaces all metadata. Omit to leave unchanged, or pass null or {} to clear it.
              Up to 16 string key-value pairs, with keys up to 64 and values up to 512
              characters.

          prompt_cache_options: Default prompt cache lifetime for future turns. Send null to clear the session
              default.

          review: Default action review for new root turns. Existing turns and their subagents
              keep their review mode.

              - `none` - Keep the existing execution behavior without automatic action review.
              - `auto_review` - Review eligible actions automatically. Deny manual approval
                fallbacks.

          spend_control: Omit to retain the limit; null or a null limit removes it without resetting
              spend.

          vault_ids: Replaces the session's referenced vaults. Omit to retain them; null or [] clears
              them.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not session_id:
            raise ValueError(f"Expected a non-empty value for `session_id` but received {session_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._post(
            path_template("/agents/sessions/{session_id}", session_id=session_id),
            body=await async_maybe_transform(
                {
                    "access_programs": access_programs,
                    "agent": agent,
                    "expires_after": expires_after,
                    "metadata": metadata,
                    "prompt_cache_options": prompt_cache_options,
                    "review": review,
                    "spend_control": spend_control,
                    "vault_ids": vault_ids,
                },
                session_update_params.SessionUpdateParams,
            ),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=AgentSession,
        )

    def list(
        self,
        *,
        after: str | Omit = omit,
        agent_id: str | Omit = omit,
        fleet_id: str | Omit = omit,
        limit: int | Omit = omit,
        metadata: Dict[str, str] | Omit = omit,
        order: Literal["asc", "desc"] | Omit = omit,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AsyncPaginator[AgentSession, AsyncCursorPage[AgentSession]]:
        """
        Lists managed agent sessions using ID-based pagination and the requested sort
        order. See
        [managing sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

        Args:
          after: Return resources after this resource ID in the selected order.

          agent_id: Only return sessions whose root agent has this ID. Omit to return sessions for
              all agents.

          fleet_id: Retained for compatibility with earlier Python clients.

          limit: The maximum number of resources to return, between 1 and 100. Defaults to 20.

          metadata: Exact string matches supplied as `metadata[key]=value`. All supplied pairs must
              match. Up to 16 pairs, with keys from 1 to 64 characters and values up to 512
              characters. New sessions and metadata updates may take time to appear in
              filtered results.

          order: The order in which resources are returned. Defaults to `desc`.

              - `asc` - Returns resources in ascending order.
              - `desc` - Returns resources in descending order.

          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return self._get_api_list(
            "/agents/sessions",
            page=AsyncCursorPage[AgentSession],
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                query=maybe_transform(
                    {
                        "after": after,
                        "agent_id": agent_id,
                        "fleet_id": fleet_id,
                        "limit": limit,
                        "metadata": metadata,
                        "order": order,
                    },
                    session_list_params.SessionListParams,
                ),
                security={"bearer_auth": True},
            ),
            model=AgentSession,
        )

    async def delete(
        self,
        session_id: str,
        *,
        # Use the following arguments if you need to pass additional parameters to the API that aren't available via kwargs.
        # The extra values given here take precedence over values defined on the client or passed to this method.
        extra_headers: Headers | None = None,
        extra_query: Query | None = None,
        extra_body: Body | None = None,
        timeout: float | httpx2.Timeout | None | NotGiven = not_given,
    ) -> AgentSessionDeleted:
        """
        Removes a managed agent session from the public API and returns a deletion
        confirmation. If backend execution has ended, deletion can cancel a still-open
        public turn and abandon unpublished outputs. Deletion may stop an active turn.
        If an active turn prevents deletion, cancel it or wait for it to finish, then
        retry. Physical cleanup may continue asynchronously. See
        [managing sessions](https://developers.openai.com/api/docs/guides/agents-api/sessions/manage).

        Args:
          extra_headers: Send extra headers

          extra_query: Add additional query parameters to the request

          extra_body: Add additional JSON properties to the request

          timeout: Override the client-level default timeout for this request, in seconds
        """
        if not session_id:
            raise ValueError(f"Expected a non-empty value for `session_id` but received {session_id!r}")
        extra_headers = {"OpenAI-Beta": "agents=v1", **(extra_headers or {})}
        return await self._delete(
            path_template("/agents/sessions/{session_id}", session_id=session_id),
            options=make_request_options(
                extra_headers=extra_headers,
                extra_query=extra_query,
                extra_body=extra_body,
                timeout=timeout,
                security={"bearer_auth": True},
            ),
            cast_to=AgentSessionDeleted,
        )


class SessionsWithRawResponse:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

        self.create = _legacy_response.to_raw_response_wrapper(
            sessions.create,
        )
        self.retrieve = _legacy_response.to_raw_response_wrapper(
            sessions.retrieve,
        )
        self.update = _legacy_response.to_raw_response_wrapper(
            sessions.update,
        )
        self.list = _legacy_response.to_raw_response_wrapper(
            sessions.list,
        )
        self.delete = _legacy_response.to_raw_response_wrapper(
            sessions.delete,
        )

    @cached_property
    def subagents(self) -> SubagentsWithRawResponse:
        return SubagentsWithRawResponse(self._sessions.subagents)

    @cached_property
    def artifacts(self) -> ArtifactsWithRawResponse:
        return ArtifactsWithRawResponse(self._sessions.artifacts)

    @cached_property
    def items(self) -> ItemsWithRawResponse:
        return ItemsWithRawResponse(self._sessions.items)

    @cached_property
    def outcome_evaluations(self) -> OutcomeEvaluationsWithRawResponse:
        return OutcomeEvaluationsWithRawResponse(self._sessions.outcome_evaluations)

    @cached_property
    def events(self) -> EventsWithRawResponse:
        return EventsWithRawResponse(self._sessions.events)

    @cached_property
    def traces(self) -> TracesWithRawResponse:
        return TracesWithRawResponse(self._sessions.traces)

    @cached_property
    def turns(self) -> TurnsWithRawResponse:
        return TurnsWithRawResponse(self._sessions.turns)


class AsyncSessionsWithRawResponse:
    def __init__(self, sessions: AsyncSessions) -> None:
        self._sessions = sessions

        self.create = _legacy_response.async_to_raw_response_wrapper(
            sessions.create,
        )
        self.retrieve = _legacy_response.async_to_raw_response_wrapper(
            sessions.retrieve,
        )
        self.update = _legacy_response.async_to_raw_response_wrapper(
            sessions.update,
        )
        self.list = _legacy_response.async_to_raw_response_wrapper(
            sessions.list,
        )
        self.delete = _legacy_response.async_to_raw_response_wrapper(
            sessions.delete,
        )

    @cached_property
    def subagents(self) -> AsyncSubagentsWithRawResponse:
        return AsyncSubagentsWithRawResponse(self._sessions.subagents)

    @cached_property
    def artifacts(self) -> AsyncArtifactsWithRawResponse:
        return AsyncArtifactsWithRawResponse(self._sessions.artifacts)

    @cached_property
    def items(self) -> AsyncItemsWithRawResponse:
        return AsyncItemsWithRawResponse(self._sessions.items)

    @cached_property
    def outcome_evaluations(self) -> AsyncOutcomeEvaluationsWithRawResponse:
        return AsyncOutcomeEvaluationsWithRawResponse(self._sessions.outcome_evaluations)

    @cached_property
    def events(self) -> AsyncEventsWithRawResponse:
        return AsyncEventsWithRawResponse(self._sessions.events)

    @cached_property
    def traces(self) -> AsyncTracesWithRawResponse:
        return AsyncTracesWithRawResponse(self._sessions.traces)

    @cached_property
    def turns(self) -> AsyncTurnsWithRawResponse:
        return AsyncTurnsWithRawResponse(self._sessions.turns)


class SessionsWithStreamingResponse:
    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

        self.create = to_streamed_response_wrapper(
            sessions.create,
        )
        self.retrieve = to_streamed_response_wrapper(
            sessions.retrieve,
        )
        self.update = to_streamed_response_wrapper(
            sessions.update,
        )
        self.list = to_streamed_response_wrapper(
            sessions.list,
        )
        self.delete = to_streamed_response_wrapper(
            sessions.delete,
        )

    @cached_property
    def subagents(self) -> SubagentsWithStreamingResponse:
        return SubagentsWithStreamingResponse(self._sessions.subagents)

    @cached_property
    def artifacts(self) -> ArtifactsWithStreamingResponse:
        return ArtifactsWithStreamingResponse(self._sessions.artifacts)

    @cached_property
    def items(self) -> ItemsWithStreamingResponse:
        return ItemsWithStreamingResponse(self._sessions.items)

    @cached_property
    def outcome_evaluations(self) -> OutcomeEvaluationsWithStreamingResponse:
        return OutcomeEvaluationsWithStreamingResponse(self._sessions.outcome_evaluations)

    @cached_property
    def events(self) -> EventsWithStreamingResponse:
        return EventsWithStreamingResponse(self._sessions.events)

    @cached_property
    def traces(self) -> TracesWithStreamingResponse:
        return TracesWithStreamingResponse(self._sessions.traces)

    @cached_property
    def turns(self) -> TurnsWithStreamingResponse:
        return TurnsWithStreamingResponse(self._sessions.turns)


class AsyncSessionsWithStreamingResponse:
    def __init__(self, sessions: AsyncSessions) -> None:
        self._sessions = sessions

        self.create = async_to_streamed_response_wrapper(
            sessions.create,
        )
        self.retrieve = async_to_streamed_response_wrapper(
            sessions.retrieve,
        )
        self.update = async_to_streamed_response_wrapper(
            sessions.update,
        )
        self.list = async_to_streamed_response_wrapper(
            sessions.list,
        )
        self.delete = async_to_streamed_response_wrapper(
            sessions.delete,
        )

    @cached_property
    def subagents(self) -> AsyncSubagentsWithStreamingResponse:
        return AsyncSubagentsWithStreamingResponse(self._sessions.subagents)

    @cached_property
    def artifacts(self) -> AsyncArtifactsWithStreamingResponse:
        return AsyncArtifactsWithStreamingResponse(self._sessions.artifacts)

    @cached_property
    def items(self) -> AsyncItemsWithStreamingResponse:
        return AsyncItemsWithStreamingResponse(self._sessions.items)

    @cached_property
    def outcome_evaluations(self) -> AsyncOutcomeEvaluationsWithStreamingResponse:
        return AsyncOutcomeEvaluationsWithStreamingResponse(self._sessions.outcome_evaluations)

    @cached_property
    def events(self) -> AsyncEventsWithStreamingResponse:
        return AsyncEventsWithStreamingResponse(self._sessions.events)

    @cached_property
    def traces(self) -> AsyncTracesWithStreamingResponse:
        return AsyncTracesWithStreamingResponse(self._sessions.traces)

    @cached_property
    def turns(self) -> AsyncTurnsWithStreamingResponse:
        return AsyncTurnsWithStreamingResponse(self._sessions.turns)
