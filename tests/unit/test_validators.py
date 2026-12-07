"""validate_skills.py and validate_brain.py on small throwaway vaults (SK-6.1, SK-6.2, KB-1..3)."""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"

FRONTMATTER = """---
title: {title}
type: resource-note
author: Test Author
status: reviewed
created: 2026-11-27
source: team
requirements: [FR-1.1]
---
"""


def run(script: str, root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPTS / script), "--root", str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


def make_vault(root: Path) -> None:
    brain = root / "brain"
    for folder in ("inbox", "projects", "areas", "resources", "archive", "_templates"):
        (brain / folder).mkdir(parents=True)
    (brain / "log.md").write_text("log\n")
    (brain / "index.md").write_text("# Index\n- [[note-a]]\n- [[note-b]]\n")
    (brain / "resources" / "note-a.md").write_text(
        FRONTMATTER.format(title="A") + "See [[note-b]].\n"
    )
    (brain / "resources" / "note-b.md").write_text(
        FRONTMATTER.format(title="B") + "See [[note-a]].\n"
    )


def make_skill(root: Path, folder: str, name: str, body: str = "Uses [[note-a]].") -> Path:
    path = root / "skills" / folder / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(
        f"---\nname: {name}\ndescription: Does a thing. Use when needed.\n---\n{body}\n"
    )
    return path


# ------------------------------------------------------------------ skills


@pytest.mark.req("SK-6.1", "SK-6.2")
def test_valid_skill_passes(tmp_path: Path) -> None:
    make_vault(tmp_path)
    make_skill(tmp_path, "local-check", "local-check")
    result = run("validate_skills.py", tmp_path)
    assert result.returncode == 0, result.stdout


@pytest.mark.req("SK-6.1")
def test_skills_in_a_group_folder_are_each_checked(tmp_path: Path) -> None:
    make_vault(tmp_path)
    make_skill(tmp_path, "brain/brain-query", "brain-query")
    assert run("validate_skills.py", tmp_path).returncode == 0
    make_skill(tmp_path, "brain/brain-refine", "wrong")
    (tmp_path / "skills" / "brain" / "empty").mkdir()
    out = run("validate_skills.py", tmp_path).stdout
    assert "skills/brain/brain-refine/SKILL.md: name 'wrong'" in out
    assert "skills/brain/empty/SKILL.md: missing" in out


@pytest.mark.req("SK-6.1")
def test_wrong_name_fails_and_names_the_file(tmp_path: Path) -> None:
    make_vault(tmp_path)
    make_skill(tmp_path, "local-check", "local-checker")
    result = run("validate_skills.py", tmp_path)
    assert result.returncode == 1
    assert "skills/local-check/SKILL.md" in result.stdout
    assert "does not match folder" in result.stdout


@pytest.mark.req("SK-6.1")
def test_uppercase_name_and_missing_description_fail(tmp_path: Path) -> None:
    make_vault(tmp_path)
    path = tmp_path / "skills" / "Bad" / "SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\nname: Bad\n---\n[[note-a]]\n")
    out = run("validate_skills.py", tmp_path).stdout
    assert "lowercase letters" in out
    assert "no description" in out


@pytest.mark.req("SK-6.2")
def test_skill_citing_only_an_inbox_note_fails(tmp_path: Path) -> None:
    make_vault(tmp_path)
    (tmp_path / "brain" / "inbox" / "draft.md").write_text(FRONTMATTER.format(title="D"))
    make_skill(tmp_path, "x", "x", body="Uses [[draft]].")
    result = run("validate_skills.py", tmp_path)
    assert result.returncode == 1
    assert "cites no distilled brain note" in result.stdout


# ------------------------------------------------------------------ brain


@pytest.mark.req("KB-1", "KB-2", "KB-3")
def test_valid_vault_passes(tmp_path: Path) -> None:
    make_vault(tmp_path)
    result = run("validate_brain.py", tmp_path)
    assert result.returncode == 0, result.stdout


@pytest.mark.req("KB-2")
def test_missing_frontmatter_field_fails(tmp_path: Path) -> None:
    make_vault(tmp_path)
    note = tmp_path / "brain" / "resources" / "note-a.md"
    note.write_text(note.read_text().replace("author: Test Author\n", ""))
    result = run("validate_brain.py", tmp_path)
    assert result.returncode == 1
    assert "brain/resources/note-a.md: frontmatter missing author" in result.stdout


@pytest.mark.req("KB-2")
def test_block_list_source_is_accepted(tmp_path: Path) -> None:
    make_vault(tmp_path)
    note = tmp_path / "brain" / "resources" / "note-a.md"
    note.write_text(
        note.read_text().replace("source: team\n", "source:\n  - https://a\n  - https://b\n")
    )
    assert run("validate_brain.py", tmp_path).returncode == 0


@pytest.mark.req("KB-3")
def test_broken_link_fails_but_code_spans_are_ignored(tmp_path: Path) -> None:
    make_vault(tmp_path)
    note = tmp_path / "brain" / "resources" / "note-a.md"
    note.write_text(
        note.read_text() + "Bad [[nowhere]]. Fine: `[[example]]`.\n```\n[[also-fine]]\n```\n"
    )
    out = run("validate_brain.py", tmp_path).stdout
    assert "broken link [[nowhere]]" in out
    assert "example" not in out
    assert "also-fine" not in out


@pytest.mark.req("KB-3")
def test_note_without_links_fails_outside_inbox_only(tmp_path: Path) -> None:
    make_vault(tmp_path)
    (tmp_path / "brain" / "inbox" / "draft.md").write_text(
        FRONTMATTER.format(title="D") + "No links.\n"
    )
    note = tmp_path / "brain" / "resources" / "note-a.md"
    note.write_text(FRONTMATTER.format(title="A") + "No links.\n")
    out = run("validate_brain.py", tmp_path).stdout
    assert "note-a.md: links to no other note" in out
    assert "draft.md" not in out


@pytest.mark.req("KB-1")
def test_note_missing_from_index_and_missing_para_folder_fail(tmp_path: Path) -> None:
    make_vault(tmp_path)
    (tmp_path / "brain" / "archive").rmdir()
    (tmp_path / "brain" / "resources" / "note-c.md").write_text(
        FRONTMATTER.format(title="C") + "[[note-a]]\n"
    )
    out = run("validate_brain.py", tmp_path).stdout
    assert "brain/archive/: PARA folder is missing" in out
    assert "note-c.md: not listed in brain/index.md" in out
