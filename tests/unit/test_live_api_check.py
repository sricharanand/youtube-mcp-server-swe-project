"""The weekly live-API script: field comparison and redaction, offline (TQ-5)."""

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import live_api_check as live  # noqa: E402

RECORDED = {"videos.list": {"items", "items[].id", "items[].snippet.title", "etag"}}
COMPLETE = {"items": [{"id": "x", "snippet": {"title": "t"}}]}


@pytest.mark.req("TQ-5")
def test_paths_lists_every_key_with_lists_flattened() -> None:
    assert live.paths({"a": [{"b": 1}, {"c": 2}], "d": {}}) == {"a", "a[].b", "a[].c", "d"}


@pytest.mark.req("TQ-5")
def test_a_response_with_every_recorded_field_is_compared_and_passes() -> None:
    report = live.compare_to_recorded([("videos.list", COMPLETE)], RECORDED)
    assert (report.missing, report.compared, report.unchecked) == ([], ["videos.list"], [])
    check = live.drift_check(report)
    assert check.status == "PASS" and "videos.list" in check.detail


@pytest.mark.req("TQ-5")
def test_a_field_that_disappeared_is_reported_as_drift() -> None:
    gone = {"items": [{"id": "x"}]}
    check = live.drift_check(live.compare_to_recorded([("videos.list", gone)], RECORDED))
    assert check.status == "DRIFT"
    assert "videos.list: items[].snippet.title" in check.detail


@pytest.mark.req("TQ-5")
def test_a_changed_envelope_field_is_not_drift() -> None:
    envelope_only = {"items": [{"id": "x", "snippet": {"title": "t"}}], "kind": "new"}
    report = live.compare_to_recorded([("videos.list", envelope_only)], RECORDED)
    assert report.missing == []  # `etag` was recorded but is not under items


@pytest.mark.req("TQ-5")
def test_no_live_response_is_skipped_and_never_a_pass() -> None:
    """The case from review: every call failed, so nothing was compared."""
    report = live.compare_to_recorded([], RECORDED)
    assert report.unchecked == ["videos.list"] and report.compared == []
    check = live.drift_check(report)
    assert check.status == "SKIPPED" and "videos.list" in check.detail


@pytest.mark.req("TQ-5")
def test_one_method_missing_from_the_live_run_is_named_and_not_a_pass() -> None:
    recorded = {**RECORDED, "search.list": {"items", "items[].id.videoId"}}
    report = live.compare_to_recorded([("videos.list", COMPLETE)], recorded)
    check = live.drift_check(report)
    assert check.status == "SKIPPED"
    assert "search.list" in check.detail and "compared: videos.list" in check.detail


@pytest.mark.req("TQ-5")
def test_an_empty_recording_is_not_counted_as_compared_or_unchecked() -> None:
    report = live.compare_to_recorded([], {"channels.list": set()})
    assert report.compared == [] and report.unchecked == []
    assert live.drift_check(report).status == "SKIPPED"


@pytest.mark.req("TQ-5")
def test_our_own_recordings_match_themselves() -> None:
    responses = [
        (path.stem.split("_", 1)[1], json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(live.CASSETTES.glob("*/*.json"))
    ]
    report = live.compare_to_recorded(responses)
    assert report.missing == [] and report.unchecked == []
    assert {"search.list", "videos.list"} <= set(report.compared)


@pytest.mark.req("TQ-5", "SEC-3")
def test_a_secret_in_an_error_message_is_redacted_from_the_report() -> None:
    secret = "planted-fake-value-for-redaction-test"  # noqa: S105 - not a real secret
    live.register_secret(secret)

    def boom() -> str:
        raise RuntimeError(f"request failed for key={secret}")

    check = live.run_check("search", boom)
    assert check.status == "FAIL"
    assert secret not in check.detail


@pytest.mark.req("TQ-5")
def test_the_worst_case_fits_inside_the_weekly_caps() -> None:
    assert live.WORST_CASE.searches <= live.MAX_SEARCHES
    assert live.WORST_CASE.units <= live.MAX_UNITS
