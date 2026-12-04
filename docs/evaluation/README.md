# How to run the ranking evaluation

This measures whether our similar-video score beats YouTube's own order, using videos that the
three of us label by hand. The result is written to `docs/evaluation.md`.

## 1. Choose the seeds

`seeds.json` lists 8 seeds, 2 for each of 4 topics. Only the first one has a video ID.
Fill in the other seven with educational videos that you can judge ("would I watch something
next in a study playlist?"). Use the 11-character ID from the link. Pick videos that are
public, are not live streams, and are not too obscure, so that YouTube returns a full pool.

## 2. Record the pools (uses the live API)

```bash
uv run python scripts/eval_ranking.py record
```

This costs 3 searches and a few units per seed, about 24 searches for 8 seeds. Check
`uv run ytintel quota` first, because the daily limit is 100 searches and the demo also needs
some. It saves each seed and its candidates in `pools/`. Commit those files: they are public
video metadata, and the report must be reproducible without the API.

## 3. Make the label sheets

```bash
uv run python scripts/eval_ranking.py sheet
```

This writes `labels/sricharan.csv`, `labels/thapan.csv` and `labels/thrissha.csv`. Every sheet
lists the same videos in the same shuffled order, and nothing in them says which variant ranked
a video. Existing sheets are never overwritten unless you pass `--force`.

## 4. Label, alone

Each person fills the `label` column of their own sheet, without looking at the others:

- **2:** I would put this next in a study playlist after the seed.
- **1:** related and usable, but not what I would pick next.
- **0:** off topic, the wrong level, or not useful.

Open the link when the title is not enough. Do not edit any other column.

## 5. Write the report

```bash
uv run python scripts/eval_ranking.py report
```

This checks that every video has a label from every rater, then writes `docs/evaluation.md`
with nDCG@10, Precision@5, the share of results from the seed's own channel, and Fleiss' kappa
for agreement. Read the result honestly. If the full score does not beat YouTube's order, say
so in the write-up and look at why.
