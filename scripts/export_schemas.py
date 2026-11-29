"""Write the JSON Schema 2020-12 input and output schema of every tool to schemas/ (IF-SW-2).

One file per tool and direction: schemas/<tool>.input.json and schemas/<tool>.output.json.
The schemas are exactly what tools/list publishes, with the dialect added. They are the
developer API reference (SE-7); scripts/gen_tool_docs.py builds docs/tools.md from them.

Usage:  uv run python scripts/export_schemas.py [--check]
  --check  write nothing; print each file that is missing, stale or extra, and exit 1 if
           there are any. tests/unit/test_schemas.py runs the same check in CI.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from mcp.server.mcpserver.tools import Tool

from ytintel.server.tools import build_tools

DIALECT = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def _document(schema: dict[str, Any], title: str) -> str:
    body = {"$schema": DIALECT, **schema, "title": title}
    return json.dumps(body, indent=2, ensure_ascii=False) + "\n"


def _schemas(tool: Tool) -> dict[str, str]:
    if tool.output_schema is None:
        raise SystemExit(f"{tool.name} has no output schema (IF-SW-2)")
    return {
        f"{tool.name}.input.json": _document(tool.parameters, f"{tool.name} input"),
        f"{tool.name}.output.json": _document(tool.output_schema, f"{tool.name} output"),
    }


def render() -> dict[str, str]:
    """File name -> content for every schema, in Table 3.3-A order."""
    files: dict[str, str] = {}
    for tool in build_tools():
        files |= _schemas(tool)
    return files


def drift(directory: Path = SCHEMA_DIR) -> list[str]:
    """One line per file in `directory` that doesn't match render()."""
    expected = render()
    problems = []
    for name, content in expected.items():
        path = directory / name
        if not path.exists():
            problems.append(f"{name}: missing")
        elif path.read_text(encoding="utf-8") != content:
            problems.append(f"{name}: out of date")
    for path in sorted(directory.glob("*.json")) if directory.exists() else []:
        if path.name not in expected:
            problems.append(f"{path.name}: no tool has this schema")
    return problems


def write(directory: Path = SCHEMA_DIR) -> None:
    directory.mkdir(exist_ok=True)
    expected = render()
    for path in directory.glob("*.json"):
        if path.name not in expected:
            path.unlink()
    for name, content in expected.items():
        (directory / name).write_text(content, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report drift")
    args = parser.parse_args(argv)
    if not args.check:
        write()
        print(f"wrote {len(render())} schemas to {SCHEMA_DIR.name}/")
        return 0
    problems = drift()
    for line in problems:
        print(line)
    if problems:
        print("Run: uv run python scripts/export_schemas.py")
        return 1
    print("schemas: up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
