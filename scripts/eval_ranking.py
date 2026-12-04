"""Ranking evaluation: our similar-video score against YouTube's own order (standout item #50).

Three steps, run from the repo root. See docs/evaluation/README.md for the full protocol.

  record   (live API, ~3 searches per seed) save each seed and its candidate pool
  sheet    write one blind CSV per rater, listing the videos to label 0, 1 or 2
  report   read the labelled CSVs and write docs/evaluation.md (nDCG@10, Precision@5,
           same-channel share, and agreement between raters)

    uv run python scripts/eval_ranking.py record
    uv run python scripts/eval_ranking.py sheet
    uv run python scripts/eval_ranking.py report

The pools are public video metadata, kept in docs/evaluation/pools/. The label files hold only
the raters' 0/1/2 judgements. No user data is involved.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from ytintel.domain import ranking_eval as metrics
from ytintel.domain.models import CategoryId, ChannelId, Untrusted, Video, VideoId
from ytintel.domain.video_scoring import build_queries, rank_similar

REPO = Path(__file__).resolve().parent.parent
EVAL_DIR = REPO / "docs" / "evaluation"
DEFAULT_RATERS = ("sricharan", "thapan", "thrissha")
VARIANTS = (
    ("a", "YouTube order (first query)"),
    ("b", "Text only (TF-IDF)"),
    ("c", "Full score (4 features, 0.25 each)"),
)
TOP = 10  # results compared per variant; also nDCG@10
MAX_SEEDS = 10  # a safety stop: 3 searches each is 30 of the day's 100
SEARCHES_PER_SEED = 3
LABELS = (0, 1, 2)
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


class EvalError(Exception):
    """A problem the person running the script can fix; printed without a traceback."""


# ------------------------------------------------------------------ video <-> json


def video_to_json(video: Video) -> dict[str, Any]:
    return {
        "id": video.id,
        "title": video.title.text,
        "description": video.description.text,
        "tags": [tag.text for tag in video.tags],
        "channel_id": video.channel_id,
        "channel_title": video.channel_title.text,
        "category_id": video.category_id,
        "duration_seconds": video.duration_seconds,
        "published_at": video.published_at.isoformat(),
        "language": video.language,
        "is_public": video.is_public,
        "age_restricted": video.age_restricted,
        "live_status": video.live_status,
    }


def video_from_json(data: dict[str, Any]) -> Video:
    return Video(
        id=VideoId(data["id"]),
        title=Untrusted(data["title"]),
        description=Untrusted(data["description"]),
        tags=tuple(Untrusted(tag) for tag in data["tags"]),
        channel_id=ChannelId(data["channel_id"]),
        channel_title=Untrusted(data["channel_title"]),
        category_id=CategoryId(data["category_id"]),
        duration_seconds=int(data["duration_seconds"]),
        published_at=datetime.fromisoformat(data["published_at"]),
        language=data["language"],
        is_public=bool(data["is_public"]),
        age_restricted=bool(data["age_restricted"]),
        live_status=data["live_status"],
    )


class Pool:
    """One seed, the ordered results of each of its search queries, and every candidate."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.topic: str = data["topic"]
        self.seed = video_from_json(data["seed"])
        self.search_order = [VideoId(i) for i in data["queries"][0]["results"]]
        self.candidates = [video_from_json(v) for v in data["candidates"]]

    def variants(self) -> dict[str, list[Video]]:
        """The top results of each variant, for the same pool and the same exclusions."""
        return {
            "a": metrics.rank_by_search_order(self.seed, self.search_order, self.candidates, TOP),
            "b": metrics.rank_by_text(self.seed, self.candidates, TOP),
            "c": [r.video for r in rank_similar(self.seed, self.candidates, TOP).ranked],
        }

    def items_to_label(self) -> list[Video]:
        """Union of every variant's top results, in an order that hides which variant said what."""
        by_id = {v.id: v for ranked in self.variants().values() for v in ranked}
        ids = sorted(by_id)
        random.Random(self.seed.id).shuffle(ids)  # noqa: S311 - a fixed order, not a secret
        return [by_id[i] for i in ids]


def load_pools(pool_dir: Path) -> dict[str, Pool]:
    files = sorted(pool_dir.glob("*.json"))
    if not files:
        raise EvalError(f"no pools in {pool_dir}; run `record` first")
    return {f.stem: Pool(json.loads(f.read_text(encoding="utf-8"))) for f in files}


# ------------------------------------------------------------------ record (live)


def cmd_record(args: argparse.Namespace) -> None:
    seeds = json.loads(args.seeds.read_text(encoding="utf-8"))["seeds"]
    todo = [s for s in seeds if s["video_id"]]
    empty = len(seeds) - len(todo)
    if not todo:
        raise EvalError(f"no video_id filled in {args.seeds}")
    if len(todo) > MAX_SEEDS:
        raise EvalError(
            f"{len(todo)} seeds is more than {MAX_SEEDS}; this would use too much quota"
        )
    if empty:
        print(f"Skipping {empty} seed(s) with no video_id yet.")

    from ytintel.adapters.clock import SystemClock  # imported here so the other steps need no API
    from ytintel.adapters.storage import Database, SqliteQuotaLedger
    from ytintel.adapters.youtube.google_provider import GoogleYouTubeProvider
    from ytintel.config import load_settings
    from ytintel.domain.models import CostEstimate, Scope
    from ytintel.services.preflight import reserved

    class NoUser:
        def credentials_for(self, scope: Scope) -> Any:
            raise RuntimeError("the evaluation only reads public data")

        def invalidate(self) -> None:
            pass

    settings = load_settings()
    clock = SystemClock()
    ledger = SqliteQuotaLedger(Database(settings.db_path))
    provider = GoogleYouTubeProvider(
        api_key=settings.require_api_key, auth=NoUser(), ledger=ledger, clock=clock
    )
    usage = ledger.usage(clock.now())
    print(f"Quota today before: {usage.searches_used} searches, {usage.units_used} units.")
    args.out.mkdir(parents=True, exist_ok=True)
    worst = CostEstimate(searches=SEARCHES_PER_SEED * len(todo), units=8 * len(todo))
    with reserved(ledger, clock, worst, "eval_ranking_record"):
        for entry in todo:
            video_id = VideoId(entry["video_id"])
            seeds_found = provider.get_videos([video_id])
            if not seeds_found or not seeds_found[0].is_public:
                raise EvalError(f"seed {video_id} is missing or not public")
            seed = seeds_found[0]
            queries: list[dict[str, Any]] = []
            ids: dict[VideoId, None] = {}
            for query in build_queries(seed):
                found = provider.search_videos(
                    query.text, max_results=50, channel_id=query.channel_id
                )
                queries.append(
                    {"text": query.text, "channel_id": query.channel_id, "results": found}
                )
                ids.update(dict.fromkeys(found))
            ids.pop(seed.id, None)
            candidates = provider.get_videos(list(ids)) if ids else []
            data = {
                "topic": entry["topic"],
                "seed": video_to_json(seed),
                "queries": queries,
                "candidates": [video_to_json(v) for v in candidates],
            }
            (args.out / f"{video_id}.json").write_text(
                json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            print(f"  {video_id} ({entry['topic']}): {len(candidates)} candidates")
    usage = ledger.usage(clock.now())
    print(f"Quota today after: {usage.searches_used} searches, {usage.units_used} units.")


# ------------------------------------------------------------------ sheet


def safe_cell(text: str) -> str:
    """Stop a spreadsheet reading a YouTube title as a formula."""
    return "'" + text if text.startswith(_FORMULA_START) else text


SHEET_HEADER = ["seed_id", "seed_title", "item_id", "title", "channel", "minutes", "url", "label"]


def cmd_sheet(args: argparse.Namespace) -> None:
    pools = load_pools(args.pools)
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[list[str]] = []
    for seed_id, pool in pools.items():
        for item in pool.items_to_label():
            rows.append(
                [
                    seed_id,
                    safe_cell(pool.seed.title.text),
                    item.id,
                    safe_cell(item.title.text),
                    safe_cell(item.channel_title.text),
                    str(round(item.duration_seconds / 60)),
                    f"https://www.youtube.com/watch?v={item.id}",
                    "",
                ]
            )
    for rater in args.raters:
        path = args.out / f"{rater}.csv"
        if path.exists() and not args.force:
            print(f"  {path.name} exists, left alone (use --force to overwrite)")
            continue
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(SHEET_HEADER)
            writer.writerows(rows)
        print(f"  wrote {path.name}: {len(rows)} videos across {len(pools)} seeds")
    print(
        'Label each video 0, 1 or 2: "would you put this next in a study playlist after the seed?"'
    )


# ------------------------------------------------------------------ report


def read_labels(label_dir: Path, raters: Sequence[str]) -> dict[str, dict[tuple[str, str], int]]:
    out: dict[str, dict[tuple[str, str], int]] = {}
    for rater in raters:
        path = label_dir / f"{rater}.csv"
        if not path.exists():
            raise EvalError(f"missing {path}")
        labels: dict[tuple[str, str], int] = {}
        with path.open(newline="", encoding="utf-8") as handle:
            for number, row in enumerate(csv.DictReader(handle), start=2):
                key = (row["seed_id"], row["item_id"])
                text = (row["label"] or "").strip()
                if text not in {str(label) for label in LABELS}:
                    raise EvalError(f"{path.name} line {number}: label {text!r} is not 0, 1 or 2")
                labels[key] = int(text)
        out[rater] = labels
    return out


def evaluate(
    pools: dict[str, Pool], labels: dict[str, dict[tuple[str, str], int]]
) -> dict[str, Any]:
    raters = list(labels)
    per_seed: dict[str, dict[str, dict[str, float]]] = {}
    ratings: list[list[int]] = []
    for seed_id, pool in pools.items():
        items = pool.items_to_label()
        missing = [(r, i.id) for r in raters for i in items if (seed_id, i.id) not in labels[r]]
        if missing:
            first_rater, first_item = missing[0]
            raise EvalError(
                f"{len(missing)} label(s) missing, e.g. {first_rater} for {first_item} "
                f"in seed {seed_id}. Were the sheets made from different pools than these?"
            )
        gains: dict[VideoId, float] = {}
        for item in items:
            row = [labels[r][(seed_id, item.id)] for r in raters]
            ratings.append(row)
            gains[item.id] = metrics.mean_gain(row)
        per_seed[seed_id] = {}
        for key, ranked in pool.variants().items():
            ids = [v.id for v in ranked]
            per_seed[seed_id][key] = {
                "ndcg": metrics.ndcg_at_k(ids, gains, metrics.K_NDCG),
                "precision": metrics.precision_at_k(ids, gains, metrics.K_PRECISION),
                "same_channel": metrics.same_channel_share(
                    pool.seed.channel_id, [v.channel_id for v in ranked]
                ),
            }
    means = {
        key: {
            name: sum(per_seed[s][key][name] for s in per_seed) / len(per_seed)
            for name in ("ndcg", "precision", "same_channel")
        }
        for key, _ in VARIANTS
    }
    return {
        "per_seed": per_seed,
        "means": means,
        "kappa": metrics.fleiss_kappa(ratings) if len(raters) >= 2 else None,
        "labelled": len(ratings),
        "raters": raters,
    }


def _kappa_words(kappa: float | None) -> str:
    if kappa is None:
        return "undefined (every rater always gave the same label)"
    bands = [(0.8, "almost perfect"), (0.6, "substantial"), (0.4, "moderate"), (0.2, "fair")]
    word = next((w for limit, w in bands if kappa >= limit), "slight or none")
    return f"{kappa:.2f} ({word} agreement, Landis and Koch scale)"


def render_report(pools: dict[str, Pool], result: dict[str, Any]) -> str:
    means = result["means"]
    lines = [
        "# Ranking evaluation",
        "",
        "Does our similar-video score put better videos first than YouTube's own order does?",
        "This page is generated by `scripts/eval_ranking.py report`. Do not edit the tables.",
        "",
        "## Method",
        "",
        f"- **Seeds:** {len(pools)} educational videos, "
        f"{len({p.topic for p in pools.values()})} topics. Each seed's candidate pool is the "
        "merged result of the 3 searches `find_similar_videos` runs, recorded once.",
        f"- **Variants**, each showing its top {TOP}, with the same exclusions "
        "(the seed, private, age-restricted, live and zero-length videos are dropped):",
        "  - (a) YouTube's order for the first query (top 5 title keywords)",
        "  - (b) text only, the TF-IDF cosine to the seed",
        "  - (c) the full score, 0.25 each for text, category, duration and channel overlap",
        f"- **Labels:** the union of every variant's top {TOP} was shuffled, hiding the variant, "
        f"and {len(result['raters'])} raters gave each video 0, 1 or 2 independently "
        '("would you put this next in a study playlist after the seed?"). '
        "A video's gain is the mean of its labels.",
        f"- **Metrics:** nDCG@{metrics.K_NDCG} against the best order of the labelled videos; "
        f"Precision@{metrics.K_PRECISION} counts a video as relevant at a mean label of "
        f"{metrics.RELEVANT_AT:g} or more; same-channel share is the part of the top "
        f"{TOP} from the seed's own channel (lower is more varied).",
        "- **Tuning:** none. The weights are the SRS defaults, so there is no tuning to leak "
        "into the reported seeds.",
        "",
        "## Results",
        "",
        f"Mean over {len(pools)} seeds.",
        "",
        f"| Variant | nDCG@{metrics.K_NDCG} | Precision@{metrics.K_PRECISION} | Same channel |",
        "| --- | --- | --- | --- |",
    ]
    for key, label in VARIANTS:
        m = means[key]
        lines.append(
            f"| ({key}) {label} | {m['ndcg']:.3f} | {m['precision']:.3f} "
            f"| {m['same_channel']:.0%} |"
        )
    delta = means["c"]["ndcg"] - means["a"]["ndcg"]
    beats = "does" if delta > 0 else "does not"
    lines += [
        "",
        f"The full score {beats} beat YouTube's order on nDCG@{metrics.K_NDCG}: "
        f"{means['c']['ndcg']:.3f} against {means['a']['ndcg']:.3f} ({delta:+.3f}).",
        "",
        "## Per seed",
        "",
        "nDCG@10 for each variant.",
        "",
        "| Seed | Topic | (a) | (b) | (c) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for seed_id, pool in pools.items():
        row = result["per_seed"][seed_id]
        title = pool.seed.title.text.replace("|", "/")[:50]
        lines.append(
            f"| {title} | {pool.topic} | "
            + " | ".join(f"{row[k]['ndcg']:.3f}" for k in ("a", "b", "c"))
            + " |"
        )
    lines += [
        "",
        "## Agreement between raters",
        "",
        f"Fleiss' kappa over {result['labelled']} labelled (seed, video) pairs: "
        f"{_kappa_words(result['kappa'])}.",
        "",
        "## Limits",
        "",
        f"- {len(pools)} seeds is a small sample, so differences of a few hundredths are noise.",
        "- Only videos some variant ranked in its top 10 were labelled. Videos nobody ranked high "
        "count as 0, which is the usual pooling assumption.",
        "- The pools come from our own three queries, so (a) is limited to the first query's "
        "results.",
        "- Raters are the three authors, who know how (c) works.",
        "",
    ]
    return "\n".join(lines)


def cmd_report(args: argparse.Namespace) -> None:
    pools = load_pools(args.pools)
    labels = read_labels(args.labels, args.raters)
    result = evaluate(pools, labels)
    args.out.write_text(render_report(pools, result), encoding="utf-8")
    for key, label in VARIANTS:
        m = result["means"][key]
        print(f"({key}) {label}: nDCG@10 {m['ndcg']:.3f}  P@5 {m['precision']:.3f}")
    print(f"Wrote {args.out}")


# ------------------------------------------------------------------ cli


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    record = sub.add_parser("record", help="save the seeds and their candidate pools (live API)")
    record.add_argument("--seeds", type=Path, default=EVAL_DIR / "seeds.json")
    record.add_argument("--out", type=Path, default=EVAL_DIR / "pools")
    record.set_defaults(run=cmd_record)

    sheet = sub.add_parser("sheet", help="write one blind label CSV per rater")
    sheet.add_argument("--pools", type=Path, default=EVAL_DIR / "pools")
    sheet.add_argument("--out", type=Path, default=EVAL_DIR / "labels")
    sheet.add_argument("--raters", nargs="+", default=list(DEFAULT_RATERS))
    sheet.add_argument("--force", action="store_true", help="overwrite sheets that exist")
    sheet.set_defaults(run=cmd_sheet)

    report = sub.add_parser("report", help="compute the metrics and write docs/evaluation.md")
    report.add_argument("--pools", type=Path, default=EVAL_DIR / "pools")
    report.add_argument("--labels", type=Path, default=EVAL_DIR / "labels")
    report.add_argument("--raters", nargs="+", default=list(DEFAULT_RATERS))
    report.add_argument("--out", type=Path, default=REPO / "docs" / "evaluation.md")
    report.set_defaults(run=cmd_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.run(args)
    except EvalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
