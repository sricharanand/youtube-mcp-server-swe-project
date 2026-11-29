"""Run the local-check eval cases and compare each result with what is expected (SK-6.3).

Usage (from the repo root):  uv run python scripts/run_local_check_evals.py
Record the printed table in docs/testing/skill-evals.md before each stage submission.
Exit code: 0 if every case matches, 1 otherwise.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
EVALS = REPO / "skills" / "local-check" / "evals" / "evals.json"


def run_case(case: dict[str, Any]) -> tuple[bool, str]:
    env = {k: v for k, v in os.environ.items() if k not in case["env_unset"]}
    cmd = [sys.executable, str(REPO / "scripts" / "local_check.py"), "--json", *case["args"]]
    proc = subprocess.run(cmd, cwd=REPO, env=env, capture_output=True, text=True, check=False)  # noqa: S603
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return False, f"no JSON report (exit {proc.returncode})"

    actual = {"overall": report["overall"]} | {s["step"]: s["status"] for s in report["steps"]}
    diffs = [
        f"{step}: expected {want}, got {actual.get(step)}"
        for step, want in case["expected"].items()
        if actual.get(step) != want
    ]
    return not diffs, "; ".join(diffs) or "matches"


def main() -> int:
    cases = json.loads(EVALS.read_text())["cases"]
    all_ok = True
    print("| Case | Name | Result | Detail |")
    print("|---|---|---|---|")
    for case in cases:
        ok, detail = run_case(case)
        all_ok &= ok
        print(f"| {case['id']} | {case['name']} | {'PASS' if ok else 'FAIL'} | {detail} |")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
