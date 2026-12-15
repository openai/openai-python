# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Union, Iterable, Optional
from typing_extensions import Literal, Required, TypeAlias, TypedDict

from ..._types import SequenceNotStr

__all__ = [
    "BetaResponseFunctionWebSearchParam",
    "Action",
    "ActionSearch",
    "ActionSearchSource",
    "ActionOpenPage",
    "ActionFindInPage",
    "Agent",
    "Result",
    "ResultText",
    "ResultImage",
]


class ActionSearchSource(TypedDict, total=False):
    """A source used in the search."""

    type: Required[Literal["url"]]
    """The type of source. Always `url`."""

    url: Required[str]
    """The URL of the source."""


class ActionSearch(TypedDict, total=False):
    """Action type "search" - Performs a web search query."""

    type: Required[Literal["search"]]
    """The action type."""

    queries: SequenceNotStr[str]
    """The search queries."""

    query: str
    """The search query."""

    sources: Iterable[ActionSearchSource]
    """The sources used in the search."""


class ActionOpenPage(TypedDict, total=False):
    """Action type "open_page" - Opens a specific URL from search results."""

    type: Required[Literal["open_page"]]
    """The action type."""

    url: Optional[str]
    """The URL opened by the model."""


class ActionFindInPage(TypedDict, total=False):
    """Action type "find_in_page": Searches for a pattern within a loaded page."""

    pattern: Required[str]
    """The pattern or text to search for within the page."""

    type: Required[Literal["find_in_page"]]
    """The action type."""

    url: Required[str]
    """The URL of the page searched for the pattern."""


Action: TypeAlias = Union[ActionSearch, ActionOpenPage, ActionFindInPage]


class Agent(TypedDict, total=False):
    """The agent that produced this item."""

    agent_name: Required[str]
    """The canonical name of the agent that produced this item."""


class ResultText(TypedDict, total=False):
    type: Required[Literal["text_result"]]

    snippet: str
    """The snippet of the webpage result."""

    title: str
    """The title of the webpage result."""

    url: str
    """The URL of the webpage result."""


class ResultImage(TypedDict, total=False):
    caption: Required[Optional[str]]
    """An optional caption describing the image result."""

    image_url: Required[str]
    """The canonical image URL for the result."""

    source_website_url: Required[str]
    """The source website that published the image."""

    thumbnail_url: Required[Optional[str]]
    """An optional thumbnail URL for the image result."""

    type: Required[Literal["image_result"]]
    """The result type. Always `image_result`."""

    image_height: int
    """Indexed original image height in pixels, when available.

    May differ from the current asset.
    """

    image_width: int
    """Indexed original image width in pixels, when available.

    May differ from the current asset.
    """

    thumbnail_height: int
    """Indexed thumbnail height in pixels, when available.

    May differ from the current asset.
    """

    thumbnail_width: int
    """Indexed thumbnail width in pixels, when available.

    May differ from the current asset.
    """


Result: TypeAlias = Union[ResultText, ResultImage]


class BetaResponseFunctionWebSearchParam(TypedDict, total=False):
    """The results of a web search tool call.

    See the
    [web search guide](https://developers.openai.com/api/docs/guides/tools-web-search) for more information.
    """

    id: Required[str]
    """The unique ID of the web search tool call."""

    action: Required[Action]
    """
    An object describing the specific action taken in this web search call. Includes
    details on how the model used the web (search, open_page, find_in_page).
    """

    status: Required[Literal["in_progress", "searching", "completed", "failed", "incomplete"]]
    """The status of the web search tool call."""

    type: Required[Literal["web_search_call"]]
    """The type of the web search tool call. Always `web_search_call`."""

    agent: Optional[Agent]
    """The agent that produced this item."""

    results: Optional[Iterable[Result]]
