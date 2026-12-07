# YouTube Video Intelligence MCP Server

Turn one YouTube video into a study playlist that fits the time you have, with a preview
you can approve in your AI client before anything is created.

![Illustration with sample data showing a playlist request, preview, approval, and
private playlist result](docs/assets/playlist-demo.gif)

*Animated illustration using sample data. This GIF is not a recording of a live session.*

## Why it's safe

- YouTube-sourced text stays in `untrusted` fields so the client can treat it as data.
- The preview makes no writes. A server-issued, single-use token binds creation to the
  exact ordered list and expires after 10 minutes.
- Clients that support elicitation show a server-controlled approval prompt. Creation uses
  write-authorized Google sign-in and produces a private playlist.

## Architecture

```mermaid
flowchart LR
    Client[AI client] -->|MCP over stdio| Server[Local ytintel server]
    Server --> Services[Tool services and domain logic]
    Services -->|Public reads and authorised account operations| YouTube[YouTube Data API v3]
    Services -->|Cache, previews and quota ledger| SQLite[(Local SQLite)]
    Server -->|OAuth credentials| Keyring[OS credential store]
```

See the [architecture and design decisions](docs/architecture.md) for the write gate,
ranking and storage details.

## Quick start

1. Clone this repository and run `uv sync` with [uv](https://docs.astral.sh/uv/).
2. Enable the YouTube Data API v3, create a restricted API key and set up
   [configuration and OAuth](docs/setup.md#1-create-the-google-cloud-project).
3. For recommendations and engagement, run `uv run ytintel auth login`. Add
   `--write` if you plan to create playlists.
4. [Connect Claude Desktop](docs/setup.md#claude-desktop), restart it and ask
   “How much YouTube quota is left?” Then try “Find videos similar to this YouTube URL.”

## Tools

| Tool | What it does |
| --- | --- |
| `find_similar_videos` | Ranks videos related to a seed video and explains the match with feature scores. |
| `find_similar_channels` | Ranks channels related to a seed channel. |
| `recommend_videos` | Builds recommendations from your likes, playlists and subscriptions. |
| `analyse_engagement` | Summarizes your activity for a date range and can compare two periods. |
| `preview_playlist` | Proposes an ordered list for a topic, duration, per-video limit and language, with optional candidate IDs. |
| `create_playlist` | Creates the approved playlist privately, in preview order. |
| `get_quota_status` | Reports the local search and unit ledger without making an API call. |

See the [tool reference](docs/tools.md) for inputs, outputs, quota and errors.

## Evaluation

| Check | Evidence |
| --- | --- |
| Clean-machine rehearsal | The team reported 9/9 prompts passing on a fresh Windows clone for v0.2.0, including a private playlist matching its preview. |
| Ranking quality | The [ranking evaluation](docs/evaluation/README.md) measures nDCG@10, Precision@5 and rater agreement. A scored report is pending. |
| Skill evaluation | See the [recorded skill evaluations](docs/testing/skill-evals.md). |

[![CI](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/workflows/ci.yml/badge.svg)](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/workflows/ci.yml)
[![OS matrix](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/workflows/os-matrix.yml/badge.svg)](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/workflows/os-matrix.yml)
[![Live API](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/workflows/live-api.yml/badge.svg)](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/workflows/live-api.yml)

## Documentation

- [Setup](docs/setup.md) and [troubleshooting](docs/troubleshooting.md)
- [Architecture](docs/architecture.md), [decision records](docs/adr/) and [tool reference](docs/tools.md)
- [Testing report](docs/testing.md), [defect log](docs/defects.md) and [traceability matrix](docs/traceability.md)
- [Changelog](CHANGELOG.md) and [release v0.2.0](https://github.com/sricharanand/youtube-mcp-server-swe-project/releases/tag/v0.2.0)

## Development

```sh
uv sync
uv run pre-commit install
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run lint-imports
```

Thapan Komaravelly, Thrissha Arcot and Sricharan Anand.

## YouTube API Services and privacy

This application **uses YouTube API Services**. By using it you agree to the
[YouTube Terms of Service](https://www.youtube.com/t/terms). Google's handling of data
is described in the [Google Privacy Policy](https://policies.google.com/privacy).

The app stores public metadata, pending playlist previews with hashed confirmation
tokens, and quota records in local SQLite. Google refresh tokens and granted scopes
are kept in your operating system's credential store. Likes, subscriptions and personal
playlists are processed in memory for the request. Scores and statistics are calculated
by this project and are independent of YouTube's own metrics.

For retention and local deletion, see the [privacy guide](docs/privacy.md). You can
also revoke access through [Google account permissions](https://myaccount.google.com/permissions).
