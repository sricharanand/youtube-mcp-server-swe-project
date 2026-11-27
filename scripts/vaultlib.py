"""Shared helpers for validate_brain.py and validate_skills.py: frontmatter and wikilinks.

No third-party YAML parser: our frontmatter is simple `key: value` lines, inline lists
`[a, b]` and block lists (`- item` lines under a key), so this small parser is enough.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]")
FENCE = re.compile(r"^(```|~~~)")

# Folders that never hold linkable notes (Obsidian ignores hidden folders too).
SKIP_DIRS = {".git", ".venv", "node_modules", ".pytest_cache", ".mypy_cache", ".ruff_cache"}


@dataclass
class Doc:
    path: Path
    frontmatter: dict[str, str | list[str]] | None  # None: no frontmatter block at all
    body: str
    errors: list[str] = field(default_factory=list)  # frontmatter syntax problems


def parse(path: Path) -> Doc:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return Doc(path, None, text)
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return Doc(path, None, text, ["frontmatter starts with --- but never closes"])

    data: dict[str, str | list[str]] = {}
    errors: list[str] = []
    key: str | None = None
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if raw.startswith((" ", "\t")) and raw.strip().startswith("- ") and key:
            current = data.get(key)
            items = current if isinstance(current, list) else []
            items.append(_unquote(raw.strip()[2:]))
            data[key] = items
            continue
        if ":" not in raw:
            errors.append(f"frontmatter line is not 'key: value': {raw.strip()[:60]}")
            continue
        key, _, value = raw.partition(":")
        key, value = key.strip(), value.strip()
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            data[key] = [_unquote(v.strip()) for v in inner.split(",")] if inner else []
        else:
            data[key] = _unquote(value)
    body = "\n".join(lines[end + 1 :])
    return Doc(path, data, body, errors)


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def wikilinks(text: str) -> list[str]:
    """Link targets in text, ignoring fenced code blocks and inline code."""
    targets: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if FENCE.match(line.strip()):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        line = re.sub(r"`[^`]*`", "", line)
        targets += [m.group(1).strip() for m in WIKILINK.finditer(line)]
    return targets


def markdown_files(root: Path) -> list[Path]:
    """Every .md file under root, skipping hidden and tool folders."""
    return [
        p
        for p in root.rglob("*.md")
        if not any(part in SKIP_DIRS or part.startswith(".") for part in p.relative_to(root).parts)
    ]
