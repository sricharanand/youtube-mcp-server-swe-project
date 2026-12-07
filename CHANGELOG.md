# Changelog

All notable changes to the YouTube Video Intelligence MCP server. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow the stage plan:
`0.1.0` is the design stage, `0.2.0` has the playlist flow working end to end,
`1.0.0-rc1` has all seven tools, and `1.0.0` is the final review.

To release: rename `[Unreleased]` to the new version and date, add a fresh empty
`[Unreleased]` above it, merge that, then push the tag. The release workflow publishes this
section as the release notes. Numbers in brackets are pull requests.

## [Unreleased]

**Added**

- Testing report, defect log and a traceability matrix built from the test markers (#179).
- `scripts/eval_server.py`, the server on made-up videos for skill evaluations, and results for
  all five `video-to-playlist` cases (#179).
- Stage 2 and Stage 3 review notes (#179).

**Fixed**

- The `video-to-playlist` skill always shows the video summary and the similar videos before the
  preview (#179).

## [1.0.0] - 2026-12-04

**Added**

- README with the pitch, the safety bullets, the architecture diagram, the tools table and a
  quick start (#174).
- Software requirements specification v1.1 (#175).
- Five evaluation cases for the `video-to-playlist` skill and the first recorded results
  (#176).

**Known limitations**

- The server cannot run on fixtures (`YTINTEL_PROVIDER=fixture` is refused), so three of the five
  `video-to-playlist` evaluation cases were not run.
- `preview_playlist` with a free-text topic can pick many short clips; the candidate-ID flow
  gives better playlists.

## [0.2.0] - 2026-12-04

**Added**

- Seven tools registered in the order of SRS Table 3.3-A, with argument checking, output
  schemas in `schemas/` and a generated `docs/tools.md` that fails CI when it goes stale
  (#123, #124, #125).
- Each `SKILL.md` served as a read-only `skill://` resource (#126).
- Scoring and maths, all pure functions with no I/O: ISO 8601 durations (#117), TF-IDF with a
  scikit-learn oracle test (#119), text cleaning and keywords (#118), video and channel link
  parsing (#116), video ranking with four features (#137), channel scoring (#154), the taste
  profile and recommender (#155), and the exact dynamic-programming playlist solver (#138).
- Services: `find_similar_videos` (#149), `find_similar_channels` (#154), `recommend_videos`
  (#155), `preview_playlist` (#146) and the `create_playlist` write gate (#153).
- Storage and quota: SQLite cache, quota ledger, previews table, cost model and pre-flight
  reservation (#130).
- YouTube provider on the official Data API v3, with read-only retries and the error map (#131).
- Google sign-in with the OS keyring and scope checks (#132); `ytintel auth logout` and
  `ytintel quota`, plus the fixture recorder and scrubber (#133).
- `preview_playlist` tool with the composition root (#152).
- `python -m ytintel` and a stdout-is-JSON-RPC system test, with Claude Desktop setup (#114).
- Security suite with a 28-payload prompt-injection corpus (#134).
- Synthetic user and video-pool fixture generator (#148).
- `local-check` skill (#106), `brain-refine` skill (#145) and a draft `video-to-playlist`
  skill (#127).
- Class, solver and FR-1 sequence diagrams (#108); ADRs 0002, 0003, 0004, 0009 and 0012
  (#139, #151, #98).
- All seven tools wired to their services: the four read tools (#161), `analyse_engagement`
  with engagement analytics and period comparison (#157, #162), and Google sign-in in the
  composition root (#164).
- `analyse_engagement` reports which capped reads (likes, subscriptions, playlists) came back
  full, so incomplete counts are labelled (#162).
- `create_playlist` asks the user directly through elicitation when the client supports it,
  showing the count, total duration and title (#165).
- System tests through the MCP interface: tool listing, published schemas and error results
  (#167), and a negative suite covering all ten error codes (#166).
- Ranking evaluation harness, metrics and label workflow (#170).
- CI: a weekly budgeted live-API smoke test (#158), `local-check` on Ubuntu, macOS and Windows
  (#159), a tag-driven release workflow, this changelog and Dependabot (#168).
- Setup and privacy guides, the `brain-query` skill and its evals (#135).
- ADRs 0006, 0007, 0008 and 0011 (#135), and 0005 and 0010 (#163); AI-session notes
  (#135, #160).

**Changed**

- Published quota costs are generated from `cost_model`, so the docs cannot disagree with the
  code (#144).
- Cached metadata is kept for 24 hours, not 30 days (#140).

**Fixed**

- Duration labels use two-digit minutes in both formatters (`04:59`) (#136).
- Video and channel links without a scheme, `/live/` links and non-Latin handles are parsed
  (#169).

## [0.1.0] - 2026-11-28

Design stage. The repository, the contracts and the continuous-integration pipeline.

**Added**

- Repository skeleton with uv, ruff, mypy in strict mode, pytest, pre-commit and import-linter
  contracts (#99), plus CODEOWNERS and the pull-request and issue templates.
- GitHub Actions pipeline: lint, tests with the network blocked, coverage gates, docs checks and
  secret scanning (#100), and validators for every `SKILL.md` and brain note (#107).
- Error catalogue with user-facing messages for all ten codes (#97), and a troubleshooting
  guide for each (#112).
- Result envelope that wraps untrusted YouTube text (#110) and tool input models that map bad
  input to `INVALID_INPUT` (#111).
- Settings loader that reads environment variables and the user config folder (#101).
- Architecture document with C4 diagrams (#96) and ADR-0001, ports and adapters (#104).
- Second brain as an Obsidian vault with a schema, templates, the `brain-ingest` skill and the
  research notes from Stage 1; notes on the OAuth spike (#102) and a session note (#109).
- The software requirements specification and its traceability matrix.

[Unreleased]: https://github.com/sricharanand/youtube-mcp-server-swe-project/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/sricharanand/youtube-mcp-server-swe-project/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/sricharanand/youtube-mcp-server-swe-project/releases/tag/v0.1.0
