"""docs/troubleshooting.md covers every error code with its exact wording (#88, plan task #101a)."""

import re
from pathlib import Path

import pytest

from ytintel.domain.errors import ErrorCode
from ytintel.server.messages import MESSAGES

DOC = Path(__file__).resolve().parents[2] / "docs" / "troubleshooting.md"
TEXT = DOC.read_text(encoding="utf-8")


def _section(code: ErrorCode) -> str:
    match = re.search(rf"^### {code}\n(.*?)(?=^##)", TEXT, flags=re.M | re.S)
    assert match, f"no '### {code}' section"
    return match.group(1)


@pytest.mark.req("QA-USE-1")
@pytest.mark.parametrize("code", list(ErrorCode))
def test_every_code_has_a_section_with_its_exact_message_and_next_step(code):
    section = _section(code)
    assert f'"{MESSAGES[code].message}"' in section
    assert f'"{MESSAGES[code].next_step}"' in section
    for part in ("**Why it happens:**", "**How to fix it:**"):
        assert part in section


@pytest.mark.req("QA-USE-1")
@pytest.mark.parametrize("code", list(ErrorCode))
def test_overview_table_lists_every_code_with_its_next_step(code):
    row = f"| [`{code}`](#{code.lower()}) |"
    line = next((ln for ln in TEXT.splitlines() if ln.startswith(row)), None)
    assert line, f"no overview row for {code}"
    assert line.rstrip().endswith(f"| {MESSAGES[code].next_step} |")


@pytest.mark.req("QA-USE-1")
def test_required_sections_exist():
    assert "## Signed out after 7 days" in TEXT
    assert "## When does my quota reset?" in TEXT
