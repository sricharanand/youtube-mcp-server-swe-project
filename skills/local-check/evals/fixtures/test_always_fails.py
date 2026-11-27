"""Eval fixture for local-check case 2: a test suite with one failing test.

Lives outside tests/, so the normal test run never collects it.
"""


def test_always_fails() -> None:
    assert 1 == 2, "deliberate failure for the local-check eval"  # noqa: S101
