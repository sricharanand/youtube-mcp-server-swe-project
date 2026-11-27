# YOUTUBE VIDEO INTELLIGENCE MCP SERVER
Thapan K, Thrissha Arcot, Sricharan Anand

## Development

Needs [uv](https://docs.astral.sh/uv/). The package supports Python 3.11 and newer; uv installs 3.12 (`.python-version`), which dev and CI use, for you.

```sh
uv sync                      # create .venv from uv.lock
uv run pre-commit install    # ruff, mypy, import-linter, gitleaks on every commit
uv run pytest                # tests
uv run ruff check . && uv run ruff format --check .
uv run mypy                  # --strict for ytintel.domain and ytintel.ports
uv run lint-imports          # domain stays pure; services never import adapters/server
```

Package layout (`src/ytintel/`): `domain/` pure logic, `ports/` interfaces, `services/` one use case per tool,
`adapters/` YouTube, OAuth and SQLite, `server/` the MCP layer, `observability/` stderr logging.
