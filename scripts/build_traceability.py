"""Fill the Test ID column of docs/traceability.csv and write docs/traceability.md (SE-5).

The tests are read from the `@pytest.mark.req(...)` markers, so the matrix only claims a test
that exists. The other columns are kept by hand in the CSV. A marker for an acceptance
sub-item such as IF-SW-1.2 counts for its requirement, IF-SW-1.

Usage:  uv run python scripts/build_traceability.py
"""

from __future__ import annotations

import ast
import csv
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MATRIX = REPO / "docs" / "traceability.csv"
PAGE = REPO / "docs" / "traceability.md"
ISSUES = "https://github.com/sricharanand/youtube-mcp-server-swe-project/issues/"

INTRO = """# Traceability matrix

Every requirement of SRS v1.1 (Appendix D), with the issues and pull requests that built it, the
tests that verify it, the skill that uses it and the brain note it rests on (SE-5).

**Team Tapoutondis:** Thrissha Arcot (BT2024024), Thapan Komaravelly (BT2024076),
Sricharan Anand (BT2024100)

The test files come from the `@pytest.mark.req` markers in `tests/`. The number after a file is
how many test functions in it carry the requirement. To list the tests of one requirement,
search `tests/` for its ID. After adding tests, run
`uv run python scripts/build_traceability.py`. The same data is in
[traceability.csv](traceability.csv).

"""


def _marker_ids(node: ast.AST) -> list[str]:
    """The IDs of every pytest.mark.req(...) call inside `node`."""
    return [
        arg.value
        for call in ast.walk(node)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "req"
        for arg in call.args
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
    ]


def tests_by_requirement(known: set[str]) -> dict[str, dict[str, int]]:
    """Requirement ID -> test file -> number of marked test functions."""
    found: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for path in sorted((REPO / "tests").rglob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_ids: list[str] = []
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "pytestmark" for t in node.targets
            ):
                module_ids += _marker_ids(node.value)
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            if not node.name.startswith("test"):
                continue
            ids = module_ids + [i for d in node.decorator_list for i in _marker_ids(d)]
            for req in {i if i in known else i.rpartition(".")[0] for i in ids} & known:
                found[req][path.relative_to(REPO / "tests").as_posix()] += 1
    return found


def _links(numbers: str) -> str:
    return ", ".join(f"[{n}]({ISSUES}{n.lstrip('#')})" for n in numbers.split())


def page(rows: list[dict[str, str]]) -> str:
    tested = sum(1 for r in rows if r["Test ID"])
    other = sum(1 for r in rows if not r["Test ID"] and not r["Other evidence"].startswith("Open"))
    still_open = [r["Req tag"] for r in rows if r["Other evidence"].startswith("Open")]
    gaps = ", ".join(still_open)
    lines = [
        "## Summary",
        "",
        "| Requirements | Count |",
        "|---|---|",
        f"| In SRS v1.1 | {len(rows)} |",
        f"| With at least one automated test | {tested} |",
        f"| Checked another way (skill evaluation, CI job or inspection) | {other} |",
        f"| With an open gap (PERF-3 is also counted as tested) | {len(still_open)} ({gaps}) |",
    ]
    section = ""
    for r in rows:
        group = r["Req tag"].rpartition("-")[0] if "." not in r["Req tag"] else ""
        group = group or r["Req tag"].partition(".")[0]
        if group != section:
            section = group
            lines += [
                "",
                f"## {section}",
                "",
                "| Requirement | SRS | Issues | PRs | Verified by | Skill | Brain note |",
                "|---|---|---|---|---|---|---|",
            ]
        parts = (r["Test ID"].replace("; ", "<br>"), r["Other evidence"])
        checks = "<br>".join(p for p in parts if p)
        lines.append(
            f"| **{r['Req tag']}** {r['Title']} | {r['Section']} | {_links(r['Issue #'])} "
            f"| {_links(r['PR #'])} | {checks} | {r['Skill']} | {r['Brain note']} |"
        )
    return INTRO + "\n".join(lines) + "\n"


def main() -> None:
    with MATRIX.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    found = tests_by_requirement({r["Req tag"] for r in rows})
    for r in rows:
        r["Test ID"] = "; ".join(f"{p} ({n})" for p, n in found.get(r["Req tag"], {}).items())
    with MATRIX.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    PAGE.write_text(page(rows), encoding="utf-8", newline="\n")
    print(f"{len(rows)} requirements, {sum(1 for r in rows if r['Test ID'])} with tests")


if __name__ == "__main__":
    main()
