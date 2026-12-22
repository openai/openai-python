# File generated from our OpenAPI spec by Castiron. See CONTRIBUTING.md for details.

from __future__ import annotations

from typing import Iterable
from typing_extensions import Literal, Required, TypedDict

__all__ = ["BetaResponseVideoMediaInputParam", "Audio", "Frame", "PromptCacheBreakpoint"]


class Audio(TypedDict, total=False):
    audio_url: Required[str]
    """
    For a client read, supply one WAV or M4A recording at least 12.5 milliseconds
    long as an inline base64 data URL. When replaying a server read, pass back the
    original `audio/pcm` data URL unchanged. It contains mono 24 kHz PCM16 audio.
    """

    start_seconds: Required[float]
    """The recording's start time in source seconds.

    For a client-executed read, match the requested start. A server read may start
    at the first available sample.
    """


class Frame(TypedDict, total=False):
    image_url: Required[str]
    """A PNG or JPEG frame as an inline base64 data URL.

    Each image may be up to 50 MiB before base64 encoding.
    """

    timestamp_seconds: Required[float]
    """The decoded frame's timestamp in source seconds.

    It must fall in the requested interval, inclusive of the start and exclusive of
    the end, with the end capped at the source duration.
    """


class PromptCacheBreakpoint(TypedDict, total=False):
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """

    mode: Required[Literal["explicit"]]
    """The breakpoint mode. Always `explicit`."""

    ttl: Literal["30m", "12h"]
    """The minimum lifetime of this cache breakpoint. Defaults to the request TTL."""


class BetaResponseVideoMediaInputParam(TypedDict, total=False):
    """Timestamped frames and audio for a requested video interval."""

    audio: Audio

    frames: Iterable[Frame]
    """Frames in strictly increasing timestamp order.

    For a client read, supply at least one frame if frames were requested. For a
    server read, replay the returned media unchanged. The requested interval may
    contain only audio or only frames, even when both were requested.
    """

    prompt_cache_breakpoint: PromptCacheBreakpoint
    """Marks the exact end of a reusable prompt prefix.

    When `ttl` is omitted, the breakpoint inherits the request's
    `prompt_cache_options.ttl`; the boundary is not rounded to a token block.
    """
