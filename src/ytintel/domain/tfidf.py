"""Sparse TF-IDF vectors and cosine similarity (FR-1.3, FR-2.3, FR-3.2).

idf = ln((1 + N) / (1 + df)) + 1 (smoothed); vectors are L2-normalised.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from math import log, sqrt

Vector = dict[str, float]


def build_idf(docs: Sequence[Sequence[str]]) -> dict[str, float]:
    n = len(docs)
    df: Counter[str] = Counter()
    for doc in docs:
        df.update(set(doc))
    return {term: log((1 + n) / (1 + count)) + 1 for term, count in df.items()}


def vectorize(tokens: Sequence[str], idf: dict[str, float]) -> Vector:
    """L2-normalised TF-IDF vector. Empty input gives {} (the zero vector)."""
    if not tokens:
        return {}
    total = len(tokens)
    raw = {t: (c / total) * idf[t] for t, c in Counter(tokens).items() if t in idf}
    norm = sqrt(sum(v * v for v in raw.values()))
    if norm == 0.0:
        return {}
    return {t: v / norm for t, v in raw.items()}


def cosine(a: Vector, b: Vector) -> float:
    """Dot product of two L2-normalised vectors, clipped to [0, 1]. Never NaN."""
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(v * b.get(t, 0.0) for t, v in a.items())
    return min(1.0, max(0.0, dot))
