"""scripts/eval_ranking.py: blind sheets and the report, offline (standout item #50)."""

import csv
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from ytintel.domain.models import CategoryId, ChannelId, Untrusted, Video, VideoId

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import eval_ranking as ev

RATERS = ["r1", "r2", "r3"]


def make_video(name: str, title: str, *, channel: str = "other", seconds: int = 600) -> Video:
    return Video(
        id=VideoId(f"{name:_<11}"[:11]),
        title=Untrusted(title),
        description=Untrusted(""),
        tags=(),
        channel_id=ChannelId(f"UCfixture{channel:_<15}"),
        channel_title=Untrusted(channel),
        category_id=CategoryId("27"),
        duration_seconds=seconds,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        language="en",
        is_public=True,
        age_restricted=False,
        live_status="none",
    )


SEED = make_video("seedvideo", "linear algebra vectors and matrices", channel="main")
GOOD = make_video("good", "linear algebra vectors matrices explained", seconds=620)
MID = make_video("mid", "matrices for computer graphics", seconds=900)
BAD = make_video("bad", "=cmd cooking pasta tonight", seconds=60)  # also starts like a formula
LABELS = {GOOD.id: 2, MID.id: 1, BAD.id: 0}


def write_pool(directory: Path, search_order: list[Video]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    data = {
        "topic": "linear algebra",
        "seed": ev.video_to_json(SEED),
        "queries": [
            {"text": "linear algebra", "channel_id": None, "results": [v.id for v in search_order]}
        ],
        "candidates": [ev.video_to_json(v) for v in (BAD, MID, GOOD)],
    }
    (directory / f"{SEED.id}.json").write_text(json.dumps(data), encoding="utf-8")


def fill_sheets(label_dir: Path, labels: dict[str, int]) -> None:
    for rater in RATERS:
        path = label_dir / f"{rater}.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            row["label"] = str(labels[VideoId(row["item_id"])])
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=ev.SHEET_HEADER)
            writer.writeheader()
            writer.writerows(rows)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    write_pool(tmp_path / "pools", search_order=[BAD, MID, GOOD])  # YouTube puts the worst first
    return tmp_path


def run(*args: str) -> int:
    return ev.main(list(args))


def sheet(workspace: Path, *extra: str) -> int:
    return run(
        "sheet", "--pools", str(workspace / "pools"), "--out", str(workspace / "labels"),
        "--raters", *RATERS, *extra,
    )  # fmt: skip


def report(workspace: Path) -> int:
    return run(
        "report", "--pools", str(workspace / "pools"), "--labels", str(workspace / "labels"),
        "--raters", *RATERS, "--out", str(workspace / "evaluation.md"),
    )  # fmt: skip


@pytest.mark.req("TQ-1")
def test_video_survives_a_round_trip_through_json() -> None:
    assert ev.video_from_json(ev.video_to_json(GOOD)) == GOOD


@pytest.mark.req("TQ-1", "SEC-2")
def test_sheets_list_every_video_once_and_say_nothing_about_the_variants(workspace: Path) -> None:
    assert sheet(workspace) == 0
    first = (workspace / "labels" / "r1.csv").read_text(encoding="utf-8")
    assert first == (workspace / "labels" / "r3.csv").read_text(encoding="utf-8")  # same order
    rows = list(csv.DictReader(first.splitlines()))
    assert sorted(r["item_id"] for r in rows) == sorted([BAD.id, MID.id, GOOD.id])
    assert all(r["label"] == "" for r in rows)
    assert {"variant", "score", "rank"}.isdisjoint(rows[0])  # blind


@pytest.mark.req("TQ-1", "SEC-2")
def test_a_title_that_looks_like_a_formula_is_neutralised_in_the_sheet(workspace: Path) -> None:
    sheet(workspace)
    rows = list(
        csv.DictReader((workspace / "labels" / "r1.csv").read_text(encoding="utf-8").splitlines())
    )
    titles = {r["item_id"]: r["title"] for r in rows}
    assert titles[BAD.id] == "'=cmd cooking pasta tonight"


@pytest.mark.req("TQ-1")
def test_sheets_are_never_overwritten_without_force(workspace: Path) -> None:
    sheet(workspace)
    path = workspace / "labels" / "r1.csv"
    path.write_text("my work", encoding="utf-8")
    sheet(workspace)
    assert path.read_text(encoding="utf-8") == "my work"
    sheet(workspace, "--force")
    assert path.read_text(encoding="utf-8").startswith("seed_id,")


@pytest.mark.req("TQ-1")
def test_the_report_says_the_full_score_beats_a_bad_youtube_order(workspace: Path) -> None:
    sheet(workspace)
    fill_sheets(workspace / "labels", LABELS)
    assert report(workspace) == 0
    text = (workspace / "evaluation.md").read_text(encoding="utf-8")
    assert "The full score does beat YouTube's order" in text
    assert "(a) YouTube order (first query)" in text
    assert "Fleiss' kappa over 3 labelled" in text


@pytest.mark.req("TQ-1")
def test_the_numbers_match_a_hand_calculation(workspace: Path) -> None:
    sheet(workspace)
    fill_sheets(workspace / "labels", LABELS)
    pools = ev.load_pools(workspace / "pools")
    result = ev.evaluate(pools, ev.read_labels(workspace / "labels", RATERS))
    seed = result["per_seed"][SEED.id]
    # YouTube's order is [bad, mid, good] with gains [0, 1, 2]; the best order is [2, 1, 0].
    worst = (0 + 1 / 1.5849625007211562 + 2 / 2) / (2 + 1 / 1.5849625007211562 + 0)
    assert seed["a"]["ndcg"] == pytest.approx(worst)
    assert seed["c"]["ndcg"] == pytest.approx(1.0)  # the full score finds good first
    assert result["kappa"] is not None and result["kappa"] == pytest.approx(1.0)


@pytest.mark.req("TQ-1")
def test_the_report_says_does_not_when_the_baseline_wins(workspace: Path) -> None:
    sheet(workspace)
    fill_sheets(workspace / "labels", {GOOD.id: 0, MID.id: 1, BAD.id: 2})  # raters like the junk
    assert report(workspace) == 0
    assert "does not beat YouTube's order" in (workspace / "evaluation.md").read_text(
        encoding="utf-8"
    )


@pytest.mark.req("TQ-1")
def test_a_missing_or_invalid_label_stops_the_report_with_a_reason(
    workspace: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sheet(workspace)
    assert report(workspace) == 1  # nothing labelled yet
    assert "is not 0, 1 or 2" in capsys.readouterr().err
    fill_sheets(workspace / "labels", LABELS)
    path = workspace / "labels" / "r2.csv"
    path.write_text(path.read_text(encoding="utf-8").replace(",2\n", ",3\n", 1), encoding="utf-8")
    assert report(workspace) == 1
    assert "r2.csv" in capsys.readouterr().err


@pytest.mark.req("TQ-1")
def test_sheets_from_other_pools_are_reported_not_ignored(
    workspace: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sheet(workspace)
    fill_sheets(workspace / "labels", LABELS)
    extra = make_video("extra", "linear algebra vectors extra")
    data = json.loads((workspace / "pools" / f"{SEED.id}.json").read_text(encoding="utf-8"))
    data["candidates"].append(ev.video_to_json(extra))
    data["queries"][0]["results"].append(extra.id)
    (workspace / "pools" / f"{SEED.id}.json").write_text(json.dumps(data), encoding="utf-8")
    assert report(workspace) == 1
    assert "different pools" in capsys.readouterr().err


@pytest.mark.req("TQ-1")
def test_no_pools_is_a_clear_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pools").mkdir()
    assert sheet(tmp_path) == 1
    assert "run `record` first" in capsys.readouterr().err


@pytest.mark.req("TQ-1")
def test_record_refuses_when_no_seed_has_an_id(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    seeds = tmp_path / "seeds.json"
    seeds.write_text(json.dumps({"seeds": [{"topic": "x", "video_id": ""}]}), encoding="utf-8")
    assert run("record", "--seeds", str(seeds), "--out", str(tmp_path / "pools")) == 1
    assert "no video_id" in capsys.readouterr().err


@pytest.mark.req("TQ-1")
def test_the_committed_seeds_file_is_valid_and_has_four_topics() -> None:
    data = json.loads((ev.EVAL_DIR / "seeds.json").read_text(encoding="utf-8"))
    assert len(data["seeds"]) == 8
    assert len({s["topic"] for s in data["seeds"]}) == 4
