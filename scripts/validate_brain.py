"""Validate the brain vault (KB-1, KB-2, KB-3, brain/SCHEMA.md). CI runs this on every PR.

Checks:
  KB-1  brain/ has the 5 PARA folders, index.md and log.md; every note outside inbox/
        is listed in index.md.
  KB-2  every note has the 7 frontmatter fields: title, type, author, status, created,
        source, requirements.
  KB-3  every note outside inbox/ links to at least 1 other note, and no [[wikilink]]
        in the vault is broken.
  SCHEMA filenames are lowercase-with-hyphens; `requirements` is a list; `created`
        is YYYY-MM-DD.
Not notes: brain/SCHEMA.md, brain/index.md, brain/log.md and brain/_templates/.

Usage:  uv run python scripts/validate_brain.py [--root REPO_ROOT]
Prints one line per problem (file: reason) and exits 1 if there are any.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from vaultlib import markdown_files, parse, wikilinks

PARA = ("inbox", "projects", "areas", "resources", "archive")
SPECIAL = {"SCHEMA.md", "index.md", "log.md"}
REQUIRED = ("title", "type", "author", "status", "created", "source", "requirements")
FILENAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*\.md$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def is_note(brain: Path, path: Path) -> bool:
    rel = path.relative_to(brain)
    return rel.parts[0] != "_templates" and not (len(rel.parts) == 1 and rel.name in SPECIAL)


def validate(root: Path) -> list[str]:
    brain = root / "brain"
    problems: list[str] = []
    if not brain.is_dir():
        return ["brain/: folder is missing (KB-1)"]

    for folder in PARA:
        if not (brain / folder).is_dir():
            problems.append(f"brain/{folder}/: PARA folder is missing (KB-1)")
    for name in ("index.md", "log.md"):
        if not (brain / name).is_file():
            problems.append(f"brain/{name}: file is missing (KB-1)")

    notes = sorted(p for p in brain.rglob("*.md") if is_note(brain, p))
    # A link may point at any Markdown file in the repo, as Obsidian resolves it.
    known = {p.stem for p in markdown_files(root)}
    index_links = (
        set(wikilinks((brain / "index.md").read_text(encoding="utf-8")))
        if (brain / "index.md").is_file()
        else set()
    )

    for path in notes:
        rel = path.relative_to(root).as_posix()
        in_inbox = path.relative_to(brain).parts[0] == "inbox"
        doc = parse(path)

        if not FILENAME.match(path.name):
            problems.append(f"{rel}: filename must be lowercase-with-hyphens (SCHEMA 3)")
        problems += [f"{rel}: {e} (KB-2)" for e in doc.errors]

        fm = doc.frontmatter
        if fm is None:
            problems.append(f"{rel}: no frontmatter block (KB-2)")
        else:
            missing = [f for f in REQUIRED if f not in fm or fm[f] in ("", None)]
            if "requirements" in fm and fm["requirements"] == []:
                missing = [f for f in missing if f != "requirements"]  # [] is allowed
            if missing:
                problems.append(f"{rel}: frontmatter missing {', '.join(missing)} (KB-2)")
            if "requirements" in fm and not isinstance(fm["requirements"], list):
                problems.append(f"{rel}: requirements must be a list, e.g. [FR-5.3] (KB-2)")
            created = fm.get("created")
            if isinstance(created, str) and created and not DATE.match(created):
                problems.append(f"{rel}: created must be YYYY-MM-DD (KB-2)")

        links = wikilinks(doc.body)
        for target in sorted(set(links)):
            if target not in known:
                problems.append(f"{rel}: broken link [[{target}]] (KB-3)")
        if not in_inbox:
            if not [t for t in links if t != path.stem]:
                problems.append(f"{rel}: links to no other note (KB-3)")
            if path.stem not in index_links:
                problems.append(f"{rel}: not listed in brain/index.md (KB-1)")

    for special in ("index.md", "log.md"):
        path = brain / special
        if path.is_file():
            for target in sorted(set(wikilinks(path.read_text(encoding="utf-8")))):
                if target not in known:
                    problems.append(f"brain/{special}: broken link [[{target}]] (KB-3)")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    root = parser.parse_args().root.resolve()
    problems = validate(root)
    for line in problems:
        print(line)
    print(f"validate_brain: {len(problems)} problem(s)" if problems else "validate_brain: OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
