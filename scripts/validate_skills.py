"""Validate every skill in skills/ (SK-6.1, SK-6.2). CI runs this on every PR.

A skill is skills/<name>/SKILL.md, or skills/<group>/<name>/SKILL.md for a group of skills
such as skills/brain/.

Checks:
  SK-6.1  frontmatter has `name` and `description`; `name` uses lowercase letters, digits
          and hyphens and equals the folder name.
  SK-6.2  the body cites at least one distilled brain note: a [[wikilink]] to a note in
          brain/ outside brain/inbox/ and brain/_templates/.

Usage:  uv run python scripts/validate_skills.py [--root REPO_ROOT]
Prints one line per problem (file: reason) and exits 1 if there are any.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from vaultlib import parse, wikilinks

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def distilled_notes(root: Path) -> set[str]:
    brain = root / "brain"
    if not brain.is_dir():
        return set()
    return {
        p.stem
        for p in brain.rglob("*.md")
        if p.relative_to(brain).parts[0] not in ("inbox", "_templates")
        and len(p.relative_to(brain).parts) > 1
    }


def skill_folders(skills: Path) -> list[Path]:
    """Every folder that should hold a SKILL.md. A group folder is replaced by its members."""
    folders: list[Path] = []
    for folder in sorted(p for p in skills.iterdir() if p.is_dir()):
        is_group = not (folder / "SKILL.md").is_file() and any(folder.glob("*/SKILL.md"))
        folders += sorted(p for p in folder.iterdir() if p.is_dir()) if is_group else [folder]
    return folders


def validate(root: Path) -> list[str]:
    skills = root / "skills"
    if not skills.is_dir():
        return []  # no skills yet is not an error
    distilled = distilled_notes(root)
    problems: list[str] = []

    for folder in skill_folders(skills):
        path = folder / "SKILL.md"
        rel = path.relative_to(root).as_posix()
        if not path.is_file():
            problems.append(f"{rel}: missing; every skill folder needs a SKILL.md (SK-6.1)")
            continue
        doc = parse(path)
        problems += [f"{rel}: {e} (SK-6.1)" for e in doc.errors]
        fm = doc.frontmatter or {}
        if doc.frontmatter is None:
            problems.append(f"{rel}: no frontmatter block (SK-6.1)")

        name = fm.get("name")
        if not isinstance(name, str) or not name:
            problems.append(f"{rel}: frontmatter has no name (SK-6.1)")
        else:
            if not NAME.match(name):
                problems.append(
                    f"{rel}: name '{name}' must use lowercase letters, digits and hyphens (SK-6.1)"
                )
            if name != folder.name:
                problems.append(
                    f"{rel}: name '{name}' does not match folder '{folder.name}' (SK-6.1)"
                )
        description = fm.get("description")
        if not isinstance(description, str) or not description.strip():
            problems.append(f"{rel}: frontmatter has no description (SK-6.1)")

        if not [t for t in wikilinks(doc.body) if t in distilled]:
            problems.append(
                f"{rel}: cites no distilled brain note; link one outside brain/inbox/ (SK-6.2)"
            )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    root = parser.parse_args().root.resolve()
    problems = validate(root)
    for line in problems:
        print(line)
    print(f"validate_skills: {len(problems)} problem(s)" if problems else "validate_skills: OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
