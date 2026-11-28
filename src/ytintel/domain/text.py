"""Tokenising YouTube text for TF-IDF (FR-1.7). Pure, no I/O."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping

_URL = re.compile(r"https?://\S+|www\.\S+")
_EMAIL = re.compile(r"\S+@\S+\.\S+")
_HASHTAG = re.compile(r"#\w+")
_TOKEN = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_YEAR = re.compile(r"(?:19|20)\d\d")

DESCRIPTION_LIMIT = 1000  # the rest is usually links and sponsors (ADR-0002)

_ENGLISH_STOPWORDS = frozenset(
    [
        "a",
        "about",
        "after",
        "all",
        "also",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "don't",
        "for",
        "from",
        "had",
        "has",
        "have",
        "he",
        "her",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "me",
        "more",
        "my",
        "no",
        "not",
        "of",
        "on",
        "one",
        "or",
        "our",
        "out",
        "so",
        "some",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "to",
        "up",
        "us",
        "was",
        "we",
        "were",
        "what",
        "when",
        "which",
        "who",
        "will",
        "with",
        "would",
        "you",
        "your",
    ]
)
_YOUTUBE_BOILERPLATE = frozenset(
    [
        "subscribe",
        "like",
        "video",
        "channel",
        "watch",
        "link",
        "http",
        "www",
        "comment",
        "episode",
        "part",
        "official",
    ]
)
STOPWORDS = _ENGLISH_STOPWORDS | _YOUTUBE_BOILERPLATE


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().replace("\u2019", "'")
    text = _URL.sub(" ", text)
    text = _EMAIL.sub(" ", text)
    return _HASHTAG.sub(" ", text)


def _keep(token: str) -> bool:
    if token in STOPWORDS or len(token) < 2:
        return False
    return not (token.isdigit() and not _YEAR.fullmatch(token))


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(normalise(text)) if _keep(t)]


def description_tokens(description: str) -> list[str]:
    return tokenize(description[:DESCRIPTION_LIMIT])


def tag_tokens(tags: Iterable[str]) -> list[str]:
    """Tokens of each tag; multi-word tags also add a joined form (linear_algebra)."""
    out: list[str] = []
    for tag in tags:
        tokens = tokenize(tag)
        out.extend(tokens)
        if len(tokens) > 1:
            out.append("_".join(tokens))
    return out


def keywords(tokens: list[str], idf: Mapping[str, float], k: int) -> list[str]:
    """Top-k tokens by TF-IDF weight; ties are broken alphabetically."""
    if k <= 0 or not tokens:
        return []
    counts = Counter(tokens)
    total = len(tokens)
    weighted = {t: (c / total) * idf.get(t, 1.0) for t, c in counts.items()}
    return sorted(weighted, key=lambda t: (-weighted[t], t))[:k]
