"""Parse YouTube video and channel references (FR-1.1, FR-2.1, FR-1.6, FR-2.6, SEC-2)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlparse


class InvalidReference(ValueError):
    """The text is not an accepted video or channel reference."""


_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
_HANDLE = re.compile(r"[A-Za-z0-9._-]{3,30}")
_USERNAME = re.compile(r"[A-Za-z0-9._-]{1,100}")

# Exact host matches only: "youtube.com.evil.com" must not pass.
_YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"})
_SHORT_HOST = "youtu.be"


@dataclass(frozen=True)
class ChannelRef:
    kind: Literal["id", "handle", "username"]
    value: str


def _split_url(text: str) -> tuple[str, list[str], str]:
    """Return (lowercase host, non-empty path segments, query) of an http(s) URL."""
    try:
        parsed = urlparse(text)
        host = (parsed.hostname or "").lower()
    except ValueError:
        raise InvalidReference("not a valid link") from None
    if parsed.scheme not in ("http", "https"):
        raise InvalidReference("only http(s) links are accepted")
    segments = [s for s in parsed.path.split("/") if s]
    return host, segments, parsed.query


def parse_video_ref(text: str) -> str:
    """Return the 11-character video ID from a watch URL, youtu.be URL,
    Shorts URL or bare ID. Raises InvalidReference otherwise."""
    text = text.strip()
    if "://" not in text:
        candidate = text
    else:
        host, segments, query = _split_url(text)
        if host == _SHORT_HOST:
            candidate = segments[0] if segments else ""
        elif host in _YOUTUBE_HOSTS:
            if segments[:1] == ["watch"]:
                candidate = parse_qs(query).get("v", [""])[0]
            elif segments[:1] == ["shorts"] and len(segments) > 1:
                candidate = segments[1]
            else:
                raise InvalidReference("not a watch, youtu.be or Shorts link")
        else:
            raise InvalidReference("not a YouTube host")
    if not _VIDEO_ID.fullmatch(candidate):
        raise InvalidReference("not an 11-character video ID")
    return candidate


def parse_channel_ref(text: str) -> ChannelRef:
    """Parse a channel URL, @handle or channel ID. Legacy /c/ links cannot be
    resolved through the API and are rejected."""
    text = text.strip()
    if "://" not in text:
        if text.startswith("@"):
            return _handle(text[1:])
        if _CHANNEL_ID.fullmatch(text):
            return ChannelRef("id", text)
        raise InvalidReference("not a channel URL, @handle or channel ID")

    host, segments, _ = _split_url(text)
    if host not in _YOUTUBE_HOSTS or not segments:
        raise InvalidReference("not a YouTube channel link")
    first = segments[0]
    if first == "channel" and len(segments) > 1:
        if not _CHANNEL_ID.fullmatch(segments[1]):
            raise InvalidReference("bad channel ID")
        return ChannelRef("id", segments[1])
    if first.startswith("@"):
        return _handle(first[1:])
    if first == "user" and len(segments) > 1 and _USERNAME.fullmatch(segments[1]):
        return ChannelRef("username", segments[1])
    raise InvalidReference("unsupported channel link (use the @handle)")


def _handle(value: str) -> ChannelRef:
    if not _HANDLE.fullmatch(value):
        raise InvalidReference("handles are 3 to 30 letters, digits, . _ -")
    return ChannelRef("handle", value)
