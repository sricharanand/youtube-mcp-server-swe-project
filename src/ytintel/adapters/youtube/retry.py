"""Exponential backoff for reads: at most 3 attempts in total (QA-REL-1).

Writes never come through here (SAFE-4).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TypeVar

MAX_ATTEMPTS = 3
BASE_DELAY_SECONDS = 0.5

T = TypeVar("T")  # Python 3.11 has no `def f[T]` syntax


def with_retries(
    attempt: Callable[[], T],
    is_retryable: Callable[[Exception], bool],
    sleep: Callable[[float], None],
    attempts: int = MAX_ATTEMPTS,
) -> T:
    for number in range(1, attempts):
        try:
            return attempt()
        except Exception as exc:
            if not is_retryable(exc):
                raise
        delay = BASE_DELAY_SECONDS * 2 ** (number - 1)
        sleep(delay + random.uniform(0, delay / 2))  # noqa: S311 - jitter, not security
    return attempt()
