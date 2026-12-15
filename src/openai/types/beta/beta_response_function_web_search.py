# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from typing import List, Union, Optional
from typing_extensions import Literal, Annotated, TypeAlias

from ..._utils import PropertyInfo
from ..._models import BaseModel

__all__ = [
    "BetaResponseFunctionWebSearch",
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


class ActionSearchSource(BaseModel):
    """A source used in the search."""

    type: Literal["url"]
    """The type of source. Always `url`."""

    url: str
    """The URL of the source."""


class ActionSearch(BaseModel):
    """Action type "search" - Performs a web search query."""

    type: Literal["search"]
    """The action type."""

    queries: Optional[List[str]] = None
    """The search queries."""

    query: Optional[str] = None
    """The search query."""

    sources: Optional[List[ActionSearchSource]] = None
    """The sources used in the search."""


class ActionOpenPage(BaseModel):
    """Action type "open_page" - Opens a specific URL from search results."""

    type: Literal["open_page"]
    """The action type."""

    url: Optional[str] = None
    """The URL opened by the model."""


class ActionFindInPage(BaseModel):
    """Action type "find_in_page": Searches for a pattern within a loaded page."""

    pattern: str
    """The pattern or text to search for within the page."""

    type: Literal["find_in_page"]
    """The action type."""

    url: str
    """The URL of the page searched for the pattern."""


Action: TypeAlias = Annotated[Union[ActionSearch, ActionOpenPage, ActionFindInPage], PropertyInfo(discriminator="type")]


class Agent(BaseModel):
    """The agent that produced this item."""

    agent_name: str
    """The canonical name of the agent that produced this item."""


class ResultText(BaseModel):
    type: Literal["text_result"]

    snippet: Optional[str] = None
    """The snippet of the webpage result."""

    title: Optional[str] = None
    """The title of the webpage result."""

    url: Optional[str] = None
    """The URL of the webpage result."""


class ResultImage(BaseModel):
    caption: Optional[str] = None
    """An optional caption describing the image result."""

    image_url: str
    """The canonical image URL for the result."""

    source_website_url: str
    """The source website that published the image."""

    thumbnail_url: Optional[str] = None
    """An optional thumbnail URL for the image result."""

    type: Literal["image_result"]
    """The result type. Always `image_result`."""

    image_height: Optional[int] = None
    """Indexed original image height in pixels, when available.

    May differ from the current asset.
    """

    image_width: Optional[int] = None
    """Indexed original image width in pixels, when available.

    May differ from the current asset.
    """

    thumbnail_height: Optional[int] = None
    """Indexed thumbnail height in pixels, when available.

    May differ from the current asset.
    """

    thumbnail_width: Optional[int] = None
    """Indexed thumbnail width in pixels, when available.

    May differ from the current asset.
    """


Result: TypeAlias = Annotated[Union[ResultText, ResultImage], PropertyInfo(discriminator="type")]


class BetaResponseFunctionWebSearch(BaseModel):
    """The results of a web search tool call.

    See the
    [web search guide](https://developers.openai.com/api/docs/guides/tools-web-search) for more information.
    """

    id: str
    """The unique ID of the web search tool call."""

    action: Action
    """
    An object describing the specific action taken in this web search call. Includes
    details on how the model used the web (search, open_page, find_in_page).
    """

    status: Literal["in_progress", "searching", "completed", "failed", "incomplete"]
    """The status of the web search tool call."""

    type: Literal["web_search_call"]
    """The type of the web search tool call. Always `web_search_call`."""

    agent: Optional[Agent] = None
    """The agent that produced this item."""

    results: Optional[List[Result]] = None
