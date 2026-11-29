"""ISO 8601 durations <-> seconds <-> mm:ss (IF-UI-2, FR-4.4, FR-5.4, FR-5.9)."""

from __future__ import annotations

import re


class DurationParseError(ValueError):
    """The text is not an ISO 8601 duration of the form YouTube uses."""


_ISO = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")


def parse_iso8601(text: str) -> int:
    """Return the duration in seconds. Supports days, hours, minutes and seconds
    (e.g. PT4M59S, PT1H, P1DT2H, P0D). Live streams report P0D, which gives 0."""
    match = _ISO.fullmatch(text)
    if match is None or not any(g is not None for g in match.groups()):
        raise DurationParseError(f"not an ISO 8601 duration: {text!r}")
    days, hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def format_mmss(seconds: int) -> str:
    """Format as mm:ss, two-digit minutes, uncapped (04:59, 75:00, 120:00).

    Two digits even below ten, so a column of durations lines up and every tool
    output reads the same (IF-UI-2). `server/envelope.format_duration` is the
    same format; this is the one the domain and the services use.
    """
    if seconds < 0:
        raise ValueError("seconds must not be negative")
    minutes, secs = divmod(seconds, 60)
    return f"{minutes:02d}:{secs:02d}"


def is_live_or_unknown(seconds: int) -> bool:
    """A zero duration means a live stream or unknown length (FR-4.4 AC-2)."""
    return seconds == 0
