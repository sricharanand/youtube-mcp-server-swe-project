import pytest

from ytintel.domain.durations import (
    DurationParseError,
    format_mmss,
    is_live_or_unknown,
    parse_iso8601,
)


@pytest.mark.req("FR-4.4", "IF-UI-2")
@pytest.mark.parametrize(
    "text, seconds",
    [
        ("PT4M59S", 299),
        ("PT5M", 300),
        ("PT19M59S", 1199),
        ("PT25M", 1500),
        ("PT1H", 3600),
        ("PT1H15M", 4500),
        ("PT1H0M0S", 3600),
        ("PT60M", 3600),  # not normalised, still valid
        ("PT59S", 59),
        ("PT0S", 0),
        ("P0D", 0),  # live stream
        ("P1DT2H", 93600),
        ("P1D", 86400),
    ],
)
def test_parse_valid(text, seconds):
    assert parse_iso8601(text) == seconds


@pytest.mark.req("FR-4.4")
@pytest.mark.parametrize(
    "text", ["", "P", "PT", "pt4m", "4:59", "PT4X", "PT-5M", "garbage", "P1W", "PT1.5H"]
)
def test_parse_invalid_raises(text):
    with pytest.raises(DurationParseError):
        parse_iso8601(text)


@pytest.mark.req("IF-UI-2", "FR-5.4")
@pytest.mark.parametrize(
    "seconds, expected",
    [
        (299, "04:59"),
        (300, "05:00"),
        (1199, "19:59"),
        (3600, "60:00"),
        (4500, "75:00"),
        (7200, "120:00"),
        (0, "00:00"),
        (5, "00:05"),
    ],
)
def test_format_mmss(seconds, expected):
    assert format_mmss(seconds) == expected


@pytest.mark.req("IF-UI-2")
@pytest.mark.parametrize("seconds", [0, 5, 59, 60, 299, 600, 3599, 3600, 7200, 86399])
def test_the_two_duration_formatters_agree(seconds):
    """A tool's output must not depend on which formatter a service reached for."""
    from ytintel.server.envelope import format_duration

    assert format_mmss(seconds) == format_duration(seconds)


@pytest.mark.req("FR-5.4")
def test_fr_5_4_ac2_total_is_sum_of_seconds_formatted_once():
    items = [parse_iso8601(t) for t in ("PT19M59S", "PT19M59S", "PT19M59S")]
    assert format_mmss(sum(items)) == "59:57"


@pytest.mark.req("FR-4.4")
def test_fr_4_4_ac2_live_stream_is_flagged():
    assert is_live_or_unknown(parse_iso8601("P0D"))
    assert not is_live_or_unknown(parse_iso8601("PT1S"))


def test_format_negative_rejected():
    with pytest.raises(ValueError):
        format_mmss(-1)
