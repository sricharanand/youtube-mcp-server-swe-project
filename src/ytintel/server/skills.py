"""Each skill's SKILL.md as a read-only MCP resource (SK-6.4, IF-SW-1, TBD-14).

- Address: skill://<folder>/SKILL.md, for every skills/<folder>/SKILL.md and every
  skills/<group>/<folder>/SKILL.md (such as skills/brain/brain-query), sorted by folder
  name. The group is not part of the address.
- The files are read when the server is built, so a restart picks up edits. Nothing is
  re-read per request, and nothing outside skills/ is ever served.
- name and description come from the SKILL.md frontmatter (SK-6.1); the folder name is
  used when the frontmatter has no name.
- When the package runs without the repository (no skills/ folder), there are simply no
  skill resources.
"""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver.resources import Resource, TextResource

SKILLS_DIR = Path(__file__).resolve().parents[3] / "skills"
MIME_TYPE = "text/markdown"


def skill_uri(folder: str) -> str:
    return f"skill://{folder}/SKILL.md"


def _frontmatter(text: str) -> dict[str, str]:
    """The one-line `key: value` pairs between the opening and closing `---`."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        key, sep, value = line.partition(":")
        if sep and not line.startswith((" ", "\t")):
            fields[key.strip()] = value.strip().strip("\"'")
    return {}  # never closed: treat as no frontmatter


def skill_folders(skills_dir: Path) -> list[Path]:
    """Folders with a SKILL.md, directly in skills/ or one group folder down."""
    paths = [*skills_dir.glob("*/SKILL.md"), *skills_dir.glob("*/*/SKILL.md")]
    return sorted((p.parent for p in paths if p.is_file()), key=lambda folder: folder.name)


def load_skill_resources(skills_dir: Path = SKILLS_DIR) -> list[Resource]:
    if not skills_dir.is_dir():
        return []
    resources: list[Resource] = []
    for folder in skill_folders(skills_dir):
        text = (folder / "SKILL.md").read_text(encoding="utf-8")
        meta = _frontmatter(text)
        resources.append(
            TextResource(
                uri=skill_uri(folder.name),
                name=meta.get("name") or folder.name,
                title=f"{folder.name} skill",
                description=meta.get("description") or None,
                mime_type=MIME_TYPE,
                text=text,
            )
        )
    return resources
