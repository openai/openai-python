# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Optional
from typing_extensions import Literal, Required, TypedDict

from ..shared.reasoning_effort import ReasoningEffort

__all__ = ["Reasoning", "Experimental", "ExperimentalPersistent"]


class ExperimentalPersistent(TypedDict, total=False):
    """
    To enable persistent reasoning, set `deadline` to `"24h"`, enable the `clock` tool, and omit `reasoning.effort` or set it to null. Tool results and mid-turn instructions keep the existing deadline. A new user turn after a final answer starts another 24 hours.
    """

    deadline: Required[Literal["24h"]]
    """Allow up to 24 hours for the turn, including time spent waiting for tools.

    The `reasoning_deadline` item records the exact UTC cutoff.
    """


class Experimental(TypedDict, total=False):
    """Experimental reasoning capabilities."""

    persistent: ExperimentalPersistent
    """
    To enable persistent reasoning, set `deadline` to `"24h"`, enable the `clock`
    tool, and omit `reasoning.effort` or set it to null. Tool results and mid-turn
    instructions keep the existing deadline. A new user turn after a final answer
    starts another 24 hours.
    """


class Reasoning(TypedDict, total=False):
    """
    Configuration options for
    [reasoning models](https://developers.openai.com/api/docs/guides/reasoning).
    """

    context: Optional[Literal["auto", "current_turn", "all_turns"]]
    """
    Controls which reasoning items are rendered back to the model on later turns. If
    omitted or set to `auto`, the model determines the context mode. The `gpt-5.6`
    model family defaults to `all_turns`; earlier models default to `current_turn`.

    When returned on a response, this is the effective reasoning context mode used
    for the response.
    """

    effort: Optional[ReasoningEffort]
    """Controls how much the model reasons.

    Lower effort can reduce latency and reasoning token use. Supported values and
    defaults depend on the model and API. Values can include `none`, `minimal`,
    `low`, `medium`, `high`, `xhigh`, and `max`.

    The schema lists `medium` as the default. If you omit this field, the model's
    default can be `none`. If you need `medium`, set it explicitly when supported. A
    client that inserts `medium` can enable reasoning and cause the API to reject a
    custom `temperature` or `top_p`.

    When creating a response, use `reasoning.effort`. In Chat Completions, use
    `reasoning_effort`. The same model can accept `max` on Responses and reject it
    on Chat Completions. Chat Completions can reject an explicit `null`. See the
    [reasoning effort examples](https://developers.openai.com/api/docs/guides/reasoning#reasoning-effort).
    """

    experimental: Experimental
    """Experimental reasoning capabilities."""

    generate_summary: Optional[Literal["auto", "concise", "detailed"]]
    """**Deprecated:** use `summary` instead.

    A summary of the reasoning performed by the model. This can be useful for
    debugging and understanding the model's reasoning process. One of `auto`,
    `concise`, or `detailed`.
    """

    mode: Union[str, Literal["standard", "pro"]]
    """Controls the reasoning execution mode for the request.

    Some models support only `standard`. With those models, omit `reasoning.mode` to
    use the default. See
    [reasoning modes](https://developers.openai.com/api/docs/guides/reasoning#reasoning-mode).

    When returned on a response, this is the effective execution mode.
    """

    summary: Optional[Literal["auto", "concise", "detailed"]]
    """A summary of the reasoning performed by the model.

    This can be useful for debugging and understanding the model's reasoning
    process. One of `auto`, `concise`, or `detailed`.

    Summary formats vary by model. Use `auto` to select the most detailed supported
    summary.
    """
