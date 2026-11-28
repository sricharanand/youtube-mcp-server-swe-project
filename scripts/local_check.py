"""local-check: does the project work on this machine? (SK-1.1, SK-1.2)

Runs 4 steps in order and reports each as PASS, FAIL or SKIPPED with a one-line reason:
  1. build   - build the wheel (uv build)
  2. tests   - run the test suite with the network blocked
  3. server  - start the MCP server over stdio and complete the handshake
  4. tool    - call get_quota_status through an MCP client
After the first FAIL, every later step is SKIPPED, not run. Overall is PASS only if all 4 pass.
Makes 0 YouTube API calls: the tests block the network and get_quota_status costs no quota.

Usage (from the repo root):
  uv run python scripts/local_check.py
  uv run python scripts/local_check.py --json
Options used by the eval cases (skills/local-check/evals/):
  --test-path PATH        run only these tests instead of the whole suite
  --server-command CMD    start the server with CMD instead of `uv run ytintel-mcp`
Exit code: 0 if overall PASS, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import anyio
from mcp import Client, StdioServerParameters

REPO = Path(__file__).resolve().parent.parent
DEFAULT_SERVER = ["uv", "run", "--frozen", "ytintel-mcp"]
STEP_NAMES = ("build", "tests", "server", "tool")
SERVER_TIMEOUT_S = 60
EXPECTED_QUOTA_FIELDS = {"units_remaining", "resets_at"}

Status = Literal["PASS", "FAIL", "SKIPPED"]


@dataclass
class StepResult:
    step: str
    status: Status
    reason: str


def _last_line(text: str) -> str:
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return lines[-1][:200] if lines else "no output"


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, check=False)  # noqa: S603


def step_build() -> StepResult:
    with tempfile.TemporaryDirectory() as out:
        proc = _run(["uv", "build", "--wheel", "--out-dir", out])
        if proc.returncode != 0:
            return StepResult("build", "FAIL", _last_line(proc.stderr or proc.stdout))
        wheels = list(Path(out).glob("*.whl"))
        return StepResult("build", "PASS", f"built {wheels[0].name}" if wheels else "built")


def step_tests(test_paths: list[str]) -> StepResult:
    proc = _run(
        [
            "uv",
            "run",
            "--frozen",
            "pytest",
            "-q",
            # Loopback only, so no test can reach YouTube (SK-1.1). Not --disable-socket:
            # on Windows that also blocks the loopback socket asyncio opens for itself.
            "--allow-hosts=127.0.0.1,::1",
            "--allow-unix-socket",
            *test_paths,
        ]
    )
    summary = _last_line(proc.stdout)
    return StepResult("tests", "PASS" if proc.returncode == 0 else "FAIL", summary)


async def _server_and_tool(server_cmd: list[str]) -> tuple[StepResult, StepResult | None]:
    params = StdioServerParameters(command=server_cmd[0], args=server_cmd[1:], cwd=REPO)
    try:
        with anyio.fail_after(SERVER_TIMEOUT_S):
            async with Client(params) as client:
                server = StepResult(
                    "server", "PASS", f"handshake OK, protocol {client.protocol_version}"
                )
                try:
                    result = await client.call_tool("get_quota_status", {})
                except Exception as err:  # any failure becomes FAIL
                    return server, StepResult("tool", "FAIL", f"call failed: {type(err).__name__}")
                return server, _judge_quota(result.is_error, result.structured_content)
    except TimeoutError:
        return StepResult("server", "FAIL", f"no handshake within {SERVER_TIMEOUT_S} s"), None
    except Exception as err:  # a server that will not start can fail in many ways
        return StepResult("server", "FAIL", f"could not start: {_describe(err)}"), None


def _describe(err: BaseException) -> str:
    """The innermost error, e.g. 'MCPError: Connection closed', not 'ExceptionGroup'."""
    while isinstance(err, BaseExceptionGroup) and err.exceptions:
        err = err.exceptions[0]
    return f"{type(err).__name__}: {str(err)[:120]}" if str(err) else type(err).__name__


def _judge_quota(is_error: bool | None, data: dict[str, object] | None) -> StepResult:
    if is_error:
        code = (data or {}).get("code", "unknown")
        return StepResult("tool", "FAIL", f"get_quota_status returned error {code}")
    missing = EXPECTED_QUOTA_FIELDS - set(data or {})
    if missing:
        return StepResult("tool", "FAIL", f"result missing {', '.join(sorted(missing))}")
    assert data is not None  # noqa: S101 - narrowed by the check above
    return StepResult(
        "tool",
        "PASS",
        f"units_remaining={data['units_remaining']}, resets_at={data['resets_at']}",
    )


def run_checks(test_paths: list[str], server_cmd: list[str]) -> list[StepResult]:
    results: list[StepResult] = []

    def failed() -> bool:
        return any(r.status == "FAIL" for r in results)

    results.append(step_build())
    if not failed():
        results.append(step_tests(test_paths))
    if not failed():
        server, tool = anyio.run(_server_and_tool, server_cmd)
        results.append(server)
        if tool is not None:
            results.append(tool)

    done = {r.step for r in results}
    first_fail = next((r.step for r in results if r.status == "FAIL"), None)
    for name in STEP_NAMES:
        if name not in done:
            results.append(StepResult(name, "SKIPPED", f"not run because {first_fail} failed"))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that the project works on this machine.")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--test-path", action="append", default=[], help="tests to run")
    parser.add_argument("--server-command", help="command that starts the server")
    args = parser.parse_args(argv)

    server_cmd = shlex.split(args.server_command) if args.server_command else DEFAULT_SERVER
    results = run_checks(args.test_path, server_cmd)
    overall: Status = "PASS" if all(r.status == "PASS" for r in results) else "FAIL"

    if args.json:
        print(json.dumps({"overall": overall, "steps": [asdict(r) for r in results]}, indent=2))
    else:
        for i, r in enumerate(results, 1):
            print(f"{i}. {r.step:<7} {r.status:<8} {r.reason}")
        print(f"Overall: {overall}")
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
