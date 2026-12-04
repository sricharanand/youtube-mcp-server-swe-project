"""Parse YouTube video and channel references (FR-1.1, FR-2.1, FR-1.6, FR-2.6, SEC-2)."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, unquote, urlparse


class InvalidReference(ValueError):
    """The text is not an accepted video or channel reference."""


_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
_CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
_HANDLE_LENGTH = range(3, 31)  # characters, not bytes
_HANDLE_PUNCTUATION = frozenset("._-")
# Letters, combining marks and digits of any script. \w is not used because it rejects the
# combining marks that Thai, Devanagari and other scripts need inside a word.
_HANDLE_CATEGORIES = frozenset("LMN")
_USERNAME = re.compile(r"[A-Za-z0-9._-]{1,100}")

# Exact host matches only: "youtube.com.evil.com" must not pass.
_YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"})
_SHORT_HOST = "youtu.be"
_KNOWN_HOSTS = _YOUTUBE_HOSTS | {_SHORT_HOST}
_ASSUMED_SCHEME = "https"  # for links pasted without one


@dataclass(frozen=True)
class ChannelRef:
    kind: Literal["id", "handle", "username"]
    value: str


def _with_scheme(text: str) -> str:
    """Add the scheme to a link pasted without one ("youtube.com/watch?v=...").

    Only when the text before the first / ? or # is exactly a YouTube host, so
    "youtube.com.evil.com/..." and bare IDs, handles and channel IDs are left alone.
    """
    host = re.split(r"[/?#]", text, maxsplit=1)[0].lower()
    return f"{_ASSUMED_SCHEME}://{text}" if host in _KNOWN_HOSTS else text


def _split_url(text: str) -> tuple[str, list[str], str]:
    """Return (lowercase host, non-empty path segments, query) of an http(s) URL.

    Segments are percent-decoded, because a link to a non-Latin handle arrives as
    youtube.com/@%E3%83%A2... and must read the same as @モ...
    """
    try:
        parsed = urlparse(text)
        host = (parsed.hostname or "").lower()
    except ValueError:
        raise InvalidReference("not a valid link") from None
    if parsed.scheme not in ("http", "https"):
        raise InvalidReference("only http(s) links are accepted")
    segments = [unquote(s) for s in parsed.path.split("/") if s]
    return host, segments, parsed.query


def parse_video_ref(text: str) -> str:
    """Return the 11-character video ID from a watch URL, youtu.be URL, Shorts or live
    URL, or a bare ID. Links may leave out the scheme. Raises InvalidReference otherwise."""
    text = _with_scheme(text.strip())
    if "://" not in text:
        candidate = text
    else:
        host, segments, query = _split_url(text)
        if host == _SHORT_HOST:
            candidate = segments[0] if segments else ""
        elif host in _YOUTUBE_HOSTS:
            if segments[:1] == ["watch"]:
                candidate = parse_qs(query).get("v", [""])[0]
            elif segments[:1] in (["shorts"], ["live"]) and len(segments) > 1:
                candidate = segments[1]
            else:
                raise InvalidReference("not a watch, youtu.be, Shorts or live link")
        else:
            raise InvalidReference("not a YouTube host")
    if not _VIDEO_ID.fullmatch(candidate):
        raise InvalidReference("not an 11-character video ID")
    return candidate


def parse_channel_ref(text: str) -> ChannelRef:
    """Parse a channel URL, @handle or channel ID. Links may leave out the scheme.
    Legacy /c/ links cannot be resolved through the API and are rejected."""
    text = _with_scheme(text.strip())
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
    value = unicodedata.normalize("NFC", value)
    allowed = all(
        ch in _HANDLE_PUNCTUATION or unicodedata.category(ch)[0] in _HANDLE_CATEGORIES
        for ch in value
    )  # no spaces, controls, or invisible format characters such as zero-width and RTL marks
    if len(value) not in _HANDLE_LENGTH or not allowed:
        raise InvalidReference("handles are 3 to 30 letters, digits, . _ -")
    return ChannelRef("handle", value)
