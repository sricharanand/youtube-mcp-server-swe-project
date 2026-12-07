"""Skills as read-only MCP resources (SK-6.4, IF-SW-1)."""

from pathlib import Path

import anyio
import pytest
from mcp import Client
from mcp.server import MCPServer

from ytintel.server import app
from ytintel.server.skills import SKILLS_DIR, load_skill_resources, skill_uri

REPO = Path(__file__).resolve().parents[2]
SKILL = "---\nname: {name}\ndescription: Does {name} things. Use when testing.\n---\n\n# {name}\n"


def _listing(server):
    async def go():
        async with Client(server) as client:
            return (
                (await client.list_resources()).resources,
                (await client.list_resource_templates()).resource_templates,
            )

    return anyio.run(go)


def _read(server, uri):
    async def go():
        async with Client(server) as client:
            return (await client.read_resource(uri)).contents

    return anyio.run(go)


def _server(skills_dir):
    return MCPServer("test", resources=load_skill_resources(skills_dir))


def _make_skills(root, *names):
    for name in names:
        (root / name).mkdir(parents=True)
        (root / name / "SKILL.md").write_text(SKILL.format(name=name), encoding="utf-8")


@pytest.mark.req("SK-6.4")
def test_skills_folder_is_the_repositorys():
    assert SKILLS_DIR == REPO / "skills"


@pytest.mark.req("SK-6.4", "IF-SW-1")
def test_one_resource_per_skill_in_the_repository():
    folders = sorted(p.parent.name for p in SKILLS_DIR.rglob("SKILL.md"))
    resources, templates = _listing(app.mcp)
    assert folders, "the repository has at least one skill"
    assert [str(r.uri) for r in resources] == [skill_uri(name) for name in folders]
    assert templates == []  # only the fixed skill files, nothing addressable by pattern


@pytest.mark.req("SK-6.4")
def test_resource_content_equals_the_file():
    for path in sorted(SKILLS_DIR.rglob("SKILL.md")):
        (content,) = _read(app.mcp, skill_uri(path.parent.name))
        assert content.text == path.read_text(encoding="utf-8")
        assert content.mime_type == "text/markdown"


@pytest.mark.req("SK-6.4")
def test_name_and_description_come_from_the_frontmatter(tmp_path):
    _make_skills(tmp_path, "beta", "alpha")
    resources, _ = _listing(_server(tmp_path))
    assert [(r.name, r.description) for r in resources] == [
        ("alpha", "Does alpha things. Use when testing."),
        ("beta", "Does beta things. Use when testing."),
    ]


@pytest.mark.req("SK-6.4")
def test_folders_without_a_skill_md_and_other_files_are_not_served(tmp_path):
    _make_skills(tmp_path, "real")
    (tmp_path / "empty").mkdir()
    (tmp_path / "real" / "evals").mkdir()
    (tmp_path / "real" / "evals" / "evals.json").write_text("{}", encoding="utf-8")
    (tmp_path / "notes.md").write_text("not a skill", encoding="utf-8")
    resources, _ = _listing(_server(tmp_path))
    assert [str(r.uri) for r in resources] == [skill_uri("real")]


@pytest.mark.req("SK-6.4")
def test_a_skill_in_a_group_folder_is_served_without_the_group(tmp_path):
    _make_skills(tmp_path, "local")
    _make_skills(tmp_path / "brain", "brain-query")
    resources, _ = _listing(_server(tmp_path))
    assert [str(r.uri) for r in resources] == [skill_uri("brain-query"), skill_uri("local")]


@pytest.mark.req("SK-6.4")
def test_a_restart_picks_up_edits(tmp_path):
    _make_skills(tmp_path, "real")
    before = _server(tmp_path)
    path = tmp_path / "real" / "SKILL.md"
    path.write_text(path.read_text(encoding="utf-8") + "\nNew step.\n", encoding="utf-8")
    # The running server keeps what it read at startup; a new one sees the edit.
    assert "New step." not in _read(before, skill_uri("real"))[0].text
    assert "New step." in _read(_server(tmp_path), skill_uri("real"))[0].text


@pytest.mark.req("SK-6.4")
def test_no_skills_folder_means_no_skill_resources(tmp_path):
    assert load_skill_resources(tmp_path / "missing") == []


@pytest.mark.req("SK-6.4", "SEC-2")
@pytest.mark.parametrize(
    "uri",
    ["skill://missing/SKILL.md", "skill://local-check/evals/evals.json", "file:///etc/passwd"],
)
def test_anything_else_cannot_be_read(uri):
    with pytest.raises(Exception):  # noqa: B017 - the SDK answers with a protocol error
        _read(app.mcp, uri)
