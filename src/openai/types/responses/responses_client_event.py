# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from .tool import Tool
from ..._utils import PropertyInfo
from ..._models import BaseModel
from .service_tier import ServiceTier
from .response_input import ResponseInput
from .response_prompt import ResponsePrompt
from .tool_choice_mcp import ToolChoiceMcp
from ..shared.metadata import Metadata
from ..shared.reasoning import Reasoning
from .tool_choice_shell import ToolChoiceShell
from .tool_choice_types import ToolChoiceTypes
from .tool_choice_custom import ToolChoiceCustom
from .response_includable import ResponseIncludable
from .tool_choice_allowed import ToolChoiceAllowed
from .tool_choice_options import ToolChoiceOptions
from .response_steer_event import ResponseSteerEvent
from .response_text_config import ResponseTextConfig
from .tool_choice_function import ToolChoiceFunction
from ..shared.responses_model import ResponsesModel
from .tool_choice_apply_patch import ToolChoiceApplyPatch
from .response_conversation_param import ResponseConversationParam
from .response_websocket_input_item import ResponseWebsocketInputItem
from .response_content_part_buffer_append_event import ResponseContentPartBufferAppendEvent
from .response_content_part_buffer_create_event import ResponseContentPartBufferCreateEvent
from .response_content_part_buffer_delete_event import ResponseContentPartBufferDeleteEvent

__all__ = [
    "ResponsesClientEvent",
    "ResponseCreate",
    "ResponseCreateAccessPrograms",
    "ResponseCreateBackgroundOptions",
    "ResponseCreateContextManagement",
    "ResponseCreateConversation",
    "ResponseCreateImage",
    "ResponseCreateModeration",
    "ResponseCreateModerationPolicy",
    "ResponseCreateModerationPolicyInput",
    "ResponseCreateModerationPolicyOutput",
    "ResponseCreatePromptCacheOptions",
    "ResponseCreateStorageRouting",
    "ResponseCreateStreamOptions",
    "ResponseCreateToolChoice",
    "ResponseCreateToolChoiceSpecificProgrammaticToolCallingParam",
    "ContextManagement",
    "Conversation",
    "Moderation",
    "ModerationPolicy",
    "ModerationPolicyInput",
    "ModerationPolicyOutput",
    "PromptCacheOptions",
    "StreamOptions",
    "ToolChoice",
    "ToolChoiceSpecificProgrammaticToolCallingParam",
]


class ResponseCreateAccessPrograms(BaseModel):
    """Domain-specific access programs to use for this request."""

    cyber: Optional[Literal["standard", "daybreak_blue", "daybreak_red"]] = None
    """The Cyber access program to use for this request.

    Supported values are `standard`, `daybreak_blue`, and `daybreak_red`. If
    omitted, the API resolves the program from the model's Cyber tier and your
    organization and project access, subject to model-specific eligibility
    restrictions. By default, models without a Cyber tier use Standard. Blue-tier
    models use Daybreak Blue when authorized; otherwise they fall back to Standard
    unless the model requires Daybreak access. Red-tier models use Daybreak Red and
    require authorization. Requests that require unavailable Daybreak access
    return 403. An implicit Standard fallback is represented by null in the
    response's access_programs field, rather than an explicit Standard selection.
    """


class ResponseCreateBackgroundOptions(BaseModel):
    """Options for background execution on HTTP requests.

    The `2h` and `8h`
    completion windows require `background: true`, Standard processing,
    and `stream: false` or omitted.
    """

    completion_window: Optional[Literal["soonest", "2h", "8h"]] = None
    """The completion window for background execution.

    Defaults to `soonest`; `2h` and `8h` select discounted background execution.
    """

    continuation_id: Optional[str] = None
    """
    A customer-provided opaque identifier used to prioritize related background
    requests. It does not add prior history to the input.
    """


class ResponseCreateContextManagement(BaseModel):
    type: str
    """The context management entry type. Currently only 'compaction' is supported."""

    compact_threshold: Optional[int] = None
    """Token threshold at which compaction should be triggered for this entry."""


ResponseCreateConversation: TypeAlias = Union[str, ResponseConversationParam, None]


class ResponseCreateImage(BaseModel):
    """Request level image options."""

    context_compression: Optional[Literal["auto", "enabled", "disabled"]] = None
    """Controls image context compression.

    The default, `auto`, depends on the model, transport, and input. WebSocket and
    HTTP requests can represent the same tool images differently, reducing prompt
    cache reuse. When replaying history with the same model, pass the `enabled` or
    `disabled` value from the earlier response's `image.context_compression` field,
    if present. Models that don't support compression reject `enabled`.
    """


class ResponseCreateModerationPolicyInput(BaseModel):
    """The moderation policy for the response input."""

    mode: Literal["score", "block"]


class ResponseCreateModerationPolicyOutput(BaseModel):
    """The moderation policy for the response output."""

    mode: Literal["score", "block"]


class ResponseCreateModerationPolicy(BaseModel):
    """The policy to apply to moderated response input and output."""

    input: Optional[ResponseCreateModerationPolicyInput] = None
    """The moderation policy for the response input."""

    output: Optional[ResponseCreateModerationPolicyOutput] = None
    """The moderation policy for the response output."""


class ResponseCreateModeration(BaseModel):
    """Configuration for running moderation on the input and output of this response."""

    model: str
    """The moderation model to use for moderated completions, e.g.

    'omni-moderation-latest'.
    """

    policy: Optional[ResponseCreateModerationPolicy] = None
    """The policy to apply to moderated response input and output."""


class ResponseCreatePromptCacheOptions(BaseModel):
    """Options for prompt caching.

    Supported for `gpt-5.6` and later models. By default, OpenAI automatically chooses one implicit cache breakpoint. You can add explicit breakpoints to content blocks with `prompt_cache_breakpoint`. Each request can write up to four breakpoints. For cache matching, OpenAI considers up to the latest 80 breakpoints in the conversation, without a content-block lookback limit. Set `mode` to `explicit` to disable the implicit breakpoint. The `ttl` defaults to `30m`. Supported lifetimes depend on the API. See the [prompt caching guide](https://developers.openai.com/api/docs/guides/prompt-caching) for current details.
    """

    comparison_response_id: Optional[str] = None
    """The ID of a response to compare when diagnosing prompt cache reuse.

    Supplying this field requests prompt cache diagnostics when the feature is
    enabled.
    """

    mode: Optional[Literal["implicit", "explicit"]] = None
    """Controls whether OpenAI automatically creates an implicit cache breakpoint.

    Defaults to `implicit`. With `implicit`, OpenAI creates one implicit breakpoint
    and writes up to the latest three explicit breakpoints in the request. With
    `explicit`, OpenAI does not create an implicit breakpoint and writes up to the
    latest four explicit breakpoints. If there are no explicit breakpoints, the
    request does not use prompt caching.
    """

    prewarm: Optional[bool] = None
    """Prepares the prompt cache without generating output.

    Defaults to `false`. When set to `true`, overrides the `generate` field to
    `false`.
    """

    ttl: Optional[Literal["30m", "12h"]] = None
    """
    The minimum lifetime applied to every implicit and explicit cache breakpoint
    written by the request. Supported values are `30m` (the default) and `12h`. The
    backend may retain cache entries for longer.
    """


class ResponseCreateStorageRouting(BaseModel):
    """Routing for customer-hosted PSP storage."""

    routing_key: Optional[str] = None
    """Customer-provided routing key for PSP storage."""


class ResponseCreateStreamOptions(BaseModel):
    """Options for streaming responses. Only set this when you set `stream: true`."""

    include_obfuscation: Optional[bool] = None
    """When true, stream obfuscation will be enabled.

    Stream obfuscation adds random characters to an `obfuscation` field on streaming
    delta events to normalize payload sizes as a mitigation to certain side-channel
    attacks. These obfuscation fields are included by default, but add a small
    amount of overhead to the data stream. You can set `include_obfuscation` to
    false to optimize for bandwidth if you trust the network links between your
    application and the OpenAI API.
    """


class ResponseCreateToolChoiceSpecificProgrammaticToolCallingParam(BaseModel):
    type: Literal["programmatic_tool_calling"]
    """The tool to call. Always `programmatic_tool_calling`."""


ResponseCreateToolChoice: TypeAlias = Union[
    ToolChoiceOptions,
    ToolChoiceAllowed,
    ToolChoiceTypes,
    ToolChoiceFunction,
    ToolChoiceMcp,
    ToolChoiceCustom,
    ResponseCreateToolChoiceSpecificProgrammaticToolCallingParam,
    ToolChoiceApplyPatch,
    ToolChoiceShell,
]


class ResponseCreate(BaseModel):
    """
    Client event for creating a response over a persistent WebSocket connection.
    This payload uses the same top-level fields as `POST /v1/responses`, plus
    WebSocket-only envelope metadata and content buffer references in user messages.
    A referenced buffer must belong to this connection and lane. The server consumes
    it once when accepting the request; no separate commit event is needed.
    Do not automatically resend a request after an error or connection loss when
    acceptance is uncertain.

    Notes:
    - `stream` is implicit over WebSocket and should not be sent.
    - `background` is not supported over WebSocket.
    - `stream_id` is WebSocket-only and is not part of `POST /v1/responses`.
    """

    type: Literal["response.create"]
    """The type of the client event. Always `response.create`."""

    access_programs: Optional[ResponseCreateAccessPrograms] = None
    """Domain-specific access programs to use for this request."""

    background: Optional[bool] = None
    """
    Whether to run the model response in the background.
    [Learn more](https://developers.openai.com/api/docs/guides/background).
    """

    background_options: Optional[ResponseCreateBackgroundOptions] = None
    """Options for background execution on HTTP requests.

    The `2h` and `8h` completion windows require `background: true`, Standard
    processing, and `stream: false` or omitted.
    """

    context_management: Optional[List[ResponseCreateContextManagement]] = None
    """Context management configuration for this request."""

    conversation: Optional[ResponseCreateConversation] = None
    """The conversation that this response belongs to.

    Items from this conversation are prepended to `input_items` for this response
    request. Input items and output items from this response are automatically added
    to this conversation after this response completes.
    """

    generate: Optional[bool] = None
    """Whether to generate output for this response.

    Defaults to true when omitted. Set to false to prepare request state without
    model output; the response ID can be used as previous_response_id on a later
    turn.
    """

    image: Optional[ResponseCreateImage] = None
    """Request level image options."""

    include: Optional[List[ResponseIncludable]] = None
    """Specify additional output data to include in the model response.

    Currently supported values are:

    - `web_search_call.action.sources`: Include the sources of the web search tool
      call.
    - `code_interpreter_call.outputs`: Includes the outputs of python code execution
      in code interpreter tool call items.
    - `computer_call_output.output.image_url`: Include image urls from the computer
      call output.
    - `file_search_call.results`: Include the search results of the file search tool
      call.
    - `message.input_image.image_url`: Include image urls from the input message.
    - `message.output_text.logprobs`: Include logprobs with assistant messages.
    - `reasoning.encrypted_content`: Includes an encrypted version of reasoning
      tokens in reasoning item outputs. This enables reasoning items to be used in
      multi-turn conversations when using the Responses API statelessly (like when
      the `store` parameter is set to `false`, or when an organization is enrolled
      in the zero data retention program).
    """

    input: Union[str, ResponseInput, List[ResponseWebsocketInputItem], None] = None
    """Input for a response over WebSocket.

    User messages may reference temporary content buffers on this connection and
    lane.
    """

    instructions: Optional[str] = None
    """A system (or developer) message inserted into the model's context.

    When using along with `previous_response_id`, the instructions from a previous
    response will not be carried over to the next response. This makes it simple to
    swap out system (or developer) messages in new responses.
    """

    max_output_tokens: Optional[int] = None
    """
    An upper bound for the number of tokens that can be generated for a response,
    including visible output tokens and
    [reasoning tokens](https://developers.openai.com/api/docs/guides/reasoning).
    """

    max_tool_calls: Optional[int] = None
    """
    The maximum number of total calls to built-in tools that can be processed in a
    response. This maximum number applies across all built-in tool calls, not per
    individual tool. Any further attempts to call a tool by the model will be
    ignored.
    """

    metadata: Optional[Metadata] = None
    """Set of 16 key-value pairs that can be attached to an object.

    This can be useful for storing additional information about the object in a
    structured format.

    Keys are strings with a maximum length of 64 characters. Values are strings with
    a maximum length of 512 characters.
    """

    model: Optional[ResponsesModel] = None
    """Model ID used to generate the response, like `gpt-6.3-astra`.

    OpenAI offers a wide range of models with different capabilities, performance
    characteristics, and price points. Refer to the
    [model guide](https://developers.openai.com/api/docs/models) to browse and
    compare available models.

    For [Daybreak](https://developers.openai.com/api/docs/guides/daybreak), use an
    explicit model ID approved for your project. Set `access_programs.cyber` to
    match your approved access.
    """

    moderation: Optional[ResponseCreateModeration] = None
    """Configuration for running moderation on the input and output of this response."""

    parallel_tool_calls: Optional[bool] = None
    """Whether to allow the model to run tool calls in parallel."""

    previous_response_id: Optional[str] = None
    """The unique ID of the previous response to the model.

    Use this to create multi-turn conversations. Learn more about
    [conversation state](https://developers.openai.com/api/docs/guides/conversation-state).
    Cannot be used in conjunction with `conversation`.
    """

    prompt: Optional[ResponsePrompt] = None
    """You can no longer use a saved prompt to create a response.

    If the API returns HTTP 400 with `error.code` set to `saved_prompts_deprecated`
    and `error.param` set to `prompt`,
    [move the prompt into your application](https://developers.openai.com/api/docs/guides/prompting/migrate-from-prompt-object).
    Remove `prompt`, fill in the template variables, and send `model` and `input`
    explicitly. Preserve the message roles, instructions, tools, and other settings.
    """

    prompt_cache_key: Optional[str] = None
    """
    Used by OpenAI to cache responses for similar requests to optimize your cache
    hit rates. Replaces the `user` field.
    [Learn more](https://developers.openai.com/api/docs/guides/prompt-caching).
    """

    prompt_cache_options: Optional[ResponseCreatePromptCacheOptions] = None
    """Options for prompt caching.

    Supported for `gpt-5.6` and later models. By default, OpenAI automatically
    chooses one implicit cache breakpoint. You can add explicit breakpoints to
    content blocks with `prompt_cache_breakpoint`. Each request can write up to four
    breakpoints. For cache matching, OpenAI considers up to the latest 80
    breakpoints in the conversation, without a content-block lookback limit. Set
    `mode` to `explicit` to disable the implicit breakpoint. The `ttl` defaults to
    `30m`. Supported lifetimes depend on the API. See the
    [prompt caching guide](https://developers.openai.com/api/docs/guides/prompt-caching)
    for current details.
    """

    prompt_cache_retention: Optional[Literal["in_memory", "24h"]] = None
    """Deprecated. Use `prompt_cache_options.ttl` instead.

    The retention policy for the prompt cache. Set to `24h` to enable extended
    prompt caching, which keeps cached prefixes active for longer, up to a maximum
    of 24 hours.
    [Learn more](https://developers.openai.com/api/docs/guides/prompt-caching#prompt-cache-retention).
    This field expresses a maximum retention policy, while
    `prompt_cache_options.ttl` expresses a minimum cache lifetime. The two fields
    are independent and do not interact. For `gpt-5.5`, `gpt-5.5-pro`, and future
    models, only `24h` is supported.

    For older models that support both `in_memory` and `24h`, the default depends on
    your organization's data retention policy:

    - Organizations without ZDR enabled default to `24h`.
    - Organizations with ZDR enabled default to `in_memory` when
      `prompt_cache_retention` is not specified.
    """

    reasoning: Optional[Reasoning] = None
    """
    Configuration options for
    [reasoning models](https://developers.openai.com/api/docs/guides/reasoning).
    """

    safety_identifier: Optional[str] = None
    """
    A stable identifier used to help detect users of your application that may be
    violating OpenAI's usage policies. The IDs should be a string that uniquely
    identifies each user, with a maximum length of 128 characters. We recommend
    hashing their username or email address, in order to avoid sending us any
    identifying information.
    [Learn more](https://developers.openai.com/api/docs/guides/safety-best-practices#implement-safety-identifiers).
    """

    service_tier: Optional[ServiceTier] = None
    """Specifies the processing type used for serving the request.

    - If set to 'auto', then the request will be processed with the service tier
      configured in the Project settings. Unless otherwise configured, the Project
      will use 'default'.
    - If set to 'default', then the request will be processed with the standard
      pricing and performance for the selected model.
    - If set to
      '[flex](https://developers.openai.com/api/docs/guides/flex-processing)', then
      the request will be processed with the Flex Processing service tier.
    - To opt-in to
      [Fast mode](https://developers.openai.com/api/docs/guides/fast-mode) at the
      request level, include the `service_tier=fast` or `service_tier=priority`
      parameter for Responses or Chat Completions. The response will show
      `service_tier=priority` regardless of if you specify `service_tier=fast` or
      `priority` in your request.
    - If set to 'ultrafast', then the request will be processed with the
      access-controlled Ultrafast Processing service tier. Check
      [Ultrafast mode](https://developers.openai.com/api/docs/guides/ultrafast-mode)
      for eligible models and access requirements. A response served through this
      tier shows `service_tier=ultrafast`.
    - When not set, the default behavior is 'auto'.

    When the `service_tier` parameter is set, the response body will include the
    `service_tier` value based on the processing mode actually used to serve the
    request. This response value may be different from the value set in the
    parameter.
    """

    storage_routing: Optional[ResponseCreateStorageRouting] = None
    """Routing for customer-hosted PSP storage."""

    store: Optional[bool] = None
    """Whether to store the generated model response for later retrieval via API.

    Defaults to true when omitted. If set to true, response data will be stored for
    at least 30 days, subject to the
    [data retention exceptions](https://developers.openai.com/api/docs/guides/your-data#v1responses).
    """

    stream: Optional[bool] = None
    """
    If set to true, the model response data will be streamed to the client as it is
    generated using
    [server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events/Using_server-sent_events#Event_stream_format).
    See the
    [Streaming section below](https://developers.openai.com/api/reference/resources/responses/streaming-events)
    for more information.
    """

    stream_id: Optional[str] = None
    """The WebSocket lane for this response.

    Requests with the same `stream_id` are processed FIFO, and events for the
    response echo the same `stream_id`.

    `stream_id` controls routing; `previous_response_id` controls conversation
    lineage, so a new lane can fork from a response created on another lane.
    """

    stream_options: Optional[ResponseCreateStreamOptions] = None
    """Options for streaming responses. Only set this when you set `stream: true`."""

    temperature: Optional[float] = None
    """What sampling temperature to use, between 0 and 2.

    Higher values like 0.8 will make the output more random, while lower values like
    0.2 will make it more focused and deterministic. We generally recommend altering
    this or `top_p` but not both. When creating a response or chat completion, omit
    `temperature` if your model and reasoning effort require the default of `1`.
    """

    text: Optional[ResponseTextConfig] = None
    """Configuration options for a text response from the model.

    Can be plain text or structured JSON data. Learn more:

    - [Text inputs and outputs](https://developers.openai.com/api/docs/guides/text)
    - [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
    """

    tool_choice: Optional[ResponseCreateToolChoice] = None
    """
    How the model should select which tool (or tools) to use when generating a
    response. See the `tools` parameter to see how to specify which tools the model
    can call.
    """

    tools: Optional[List[Tool]] = None
    """An array of tools the model may call while generating a response.

    You can specify which tool to use by setting the `tool_choice` parameter.

    We support the following categories of tools:

    - **Built-in tools**: Tools that are provided by OpenAI that extend the model's
      capabilities, like
      [web search](https://developers.openai.com/api/docs/guides/tools-web-search)
      or
      [file search](https://developers.openai.com/api/docs/guides/tools-file-search).
      Learn more about
      [built-in tools](https://developers.openai.com/api/docs/guides/tools).
    - **MCP Tools**: Integrations with third-party systems via custom MCP servers or
      predefined connectors such as Google Drive and SharePoint. Learn more about
      [MCP Tools](https://developers.openai.com/api/docs/guides/tools-connectors-mcp).
    - **Function calls (custom tools)**: Functions that are defined by you, enabling
      the model to call your own code with strongly typed arguments and outputs.
      Learn more about
      [function calling](https://developers.openai.com/api/docs/guides/function-calling).
      You can also use custom tools to call your own code.
    """

    top_logprobs: Optional[int] = None
    """
    An integer between 0 and 20 specifying the maximum number of most likely tokens
    to return at each token position, each with an associated log probability. In
    some cases, the number of returned tokens may be fewer than requested.
    """

    top_p: Optional[float] = None
    """
    An alternative to sampling with temperature, called nucleus sampling, where the
    model considers the results of the tokens with top_p probability mass. So 0.1
    means only the tokens comprising the top 10% probability mass are considered.

    We generally recommend altering this or `temperature` but not both. The schema
    lists `1` as the default. When creating a response or chat completion, omit
    `top_p` to use the default for your model and API. Responses can reject an
    explicit `1` with reasoning enabled. Chat Completions can reject `0` even with
    reasoning disabled. See the
    [reasoning effort examples](https://developers.openai.com/api/docs/guides/reasoning#reasoning-effort).
    """

    truncation: Optional[Literal["auto", "disabled"]] = None
    """The truncation strategy to use for the model response.

    - `auto`: If the input to this Response exceeds the model's context window size,
      the model will truncate the response to fit the context window by dropping
      items from the beginning of the conversation. On some models, trimming can
      begin earlier because the API subtracts the model's maximum output allowance
      from its input limit, even if you set a lower `max_output_tokens`.
    - `disabled` (default): If the input size will exceed the context window size
      for a model, the request will fail with a 400 error.
    """

    user: Optional[str] = None
    """This field is being replaced by `safety_identifier` and `prompt_cache_key`.

    Use `prompt_cache_key` instead to maintain caching optimizations. A stable
    identifier for your end-users. Used to boost cache hit rates by better bucketing
    similar requests and to help OpenAI detect and prevent abuse.
    [Learn more](https://developers.openai.com/api/docs/guides/safety-best-practices#implement-safety-identifiers).
    """


ResponsesClientEvent: TypeAlias = Annotated[
    Union[
        ResponseCreate,
        ResponseSteerEvent,
        ResponseContentPartBufferCreateEvent,
        ResponseContentPartBufferAppendEvent,
        ResponseContentPartBufferDeleteEvent,
    ],
    PropertyInfo(discriminator="type"),
]

ContextManagement: TypeAlias = ResponseCreateContextManagement

Conversation: TypeAlias = ResponseCreateConversation

Moderation: TypeAlias = ResponseCreateModeration

ModerationPolicy: TypeAlias = ResponseCreateModerationPolicy

ModerationPolicyInput: TypeAlias = ResponseCreateModerationPolicyInput

ModerationPolicyOutput: TypeAlias = ResponseCreateModerationPolicyOutput

PromptCacheOptions: TypeAlias = ResponseCreatePromptCacheOptions

StreamOptions: TypeAlias = ResponseCreateStreamOptions

ToolChoice: TypeAlias = ResponseCreateToolChoice

ToolChoiceSpecificProgrammaticToolCallingParam: TypeAlias = ResponseCreateToolChoiceSpecificProgrammaticToolCallingParam
