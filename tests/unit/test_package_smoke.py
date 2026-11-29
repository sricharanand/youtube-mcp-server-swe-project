"""Smoke tests for the repo skeleton (#1).

These stay useful after the skeleton: they catch a broken install and any
import-time print that would corrupt the stdio JSON-RPC stream.
"""

import importlib
import subprocess
import sys

import pytest

SUBPACKAGES = [
    "ytintel",
    "ytintel.domain",
    "ytintel.ports",
    "ytintel.services",
    "ytintel.adapters",
    "ytintel.adapters.youtube",
    "ytintel.adapters.storage",
    "ytintel.adapters.auth",
    "ytintel.observability",
    "ytintel.server",
]


@pytest.mark.req("QA-PORT-1")
@pytest.mark.parametrize("name", SUBPACKAGES)
def test_subpackage_imports(name: str) -> None:
    assert importlib.import_module(name) is not None


@pytest.mark.req("IF-COM-1")
def test_importing_server_writes_nothing_to_stdout() -> None:
    # Fresh interpreter so module caching in this process cannot hide output.
    proc = subprocess.run(
        [sys.executable, "-c", "import ytintel.server.app"],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""
