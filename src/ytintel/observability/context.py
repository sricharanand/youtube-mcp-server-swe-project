"""What the current tool call is, and what it has spent so far.

Held in a context variable so the provider can label ledger entries with the tool name and
reservation without every port method taking them as arguments (IF-SW-7, QA-OBS-1).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from ytintel.domain.models import ReservationId

NO_TOOL = "-"  # a call made outside a tool, e.g. the fixture recorder


@dataclass(slots=True)
class ToolCall:
    tool: str
    reservation: ReservationId | None = None
    searches: int = 0
    units: int = 0
    outcome: str = "ok"  # "ok" or an error code


_current: ContextVar[ToolCall | None] = ContextVar("ytintel_tool_call", default=None)


def current_call() -> ToolCall | None:
    return _current.get()


@contextmanager
def bind_call(call: ToolCall) -> Iterator[ToolCall]:
    token = _current.set(call)
    try:
        yield call
    finally:
        _current.reset(token)
