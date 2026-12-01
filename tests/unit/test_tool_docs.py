"""docs/tools.md is generated and kept in step with the code (SE-7, IF-SW-2, #77)."""

import re
import sys
from pathlib import Path

import pytest

from ytintel.domain import cost_model
from ytintel.server.tools import TOOL_SPECS, TOOLS_BY_NAME

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import gen_tool_docs  # noqa: E402

DOC = REPO / "docs" / "tools.md"


@pytest.mark.req("SE-7")
def test_tools_md_matches_the_generator():
    assert DOC.read_text(encoding="utf-8") == gen_tool_docs.render(), (
        "run: uv run python scripts/gen_tool_docs.py"
    )


@pytest.mark.req("SE-7")
def test_every_tool_is_documented_in_table_order():
    headings = re.findall(r"^## `(\w+)`$", DOC.read_text(encoding="utf-8"), re.MULTILINE)
    assert headings == [spec.name for spec in TOOL_SPECS]


@pytest.mark.req("SE-7")
@pytest.mark.parametrize("spec", TOOL_SPECS, ids=lambda spec: spec.name)
def test_each_section_has_cost_errors_inputs_and_outputs(spec):
    text = DOC.read_text(encoding="utf-8")
    section = text.split(f"## `{spec.name}`", 1)[1].split("\n## ", 1)[0]
    assert f"- Quota cost: {spec.quota_cost}" in section
    for code in spec.errors:
        assert f"[`{code}`]" in section
    assert f"### `{spec.name}` inputs" in section
    assert f"### `{spec.name}` output" in section


@pytest.mark.req("SE-7", "QA-USE-1")
def test_error_links_point_at_existing_troubleshooting_sections():
    anchors = {
        heading.lower()
        for heading in re.findall(
            r"^### (\w+)$", (REPO / "docs" / "troubleshooting.md").read_text(), re.MULTILINE
        )
    }
    links = set(re.findall(r"troubleshooting\.md#(\w+)", DOC.read_text(encoding="utf-8")))
    assert links and links <= anchors


@pytest.mark.req("AUTH-7", "SE-7")
@pytest.mark.parametrize(
    ("tool", "estimate"),
    [
        ("find_similar_videos", cost_model.similar_videos()),
        ("find_similar_channels", cost_model.similar_channels()),
        ("recommend_videos", cost_model.recommend()),
        ("analyse_engagement", cost_model.engagement()),
        ("preview_playlist", cost_model.preview()),
    ],
)
def test_the_published_cost_is_the_cost_preflight_reserves(tool, estimate):
    """docs/tools.md must not promise a number different from the one we enforce."""
    published = TOOLS_BY_NAME[tool].quota_cost
    assert f"{estimate.units} units" in published
    if estimate.searches:
        assert f"{estimate.searches} searches" in published


@pytest.mark.req("AUTH-7")
def test_the_published_create_cost_matches_the_team_decision():
    published = TOOLS_BY_NAME["create_playlist"].quota_cost
    assert f"{cost_model.create_playlist(10).units} units for 10 videos" in published
    assert cost_model.create_playlist(8).units == 451  # 1 + 50 + 50 x 8
