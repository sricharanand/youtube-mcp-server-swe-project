---
name: local-check
description: Checks that the ytintel MCP server works on this machine by building it, running the tests, starting the server and calling get_quota_status, then reports PASS, FAIL or SKIPPED for each step. Use after cloning the repo, after changing dependencies, before opening a pull request, or when someone says "it doesn't work on my machine".
---

# local-check

Verifies the project end to end on the current machine (SK-1.1, SK-1.2). It makes 0 YouTube API calls and needs no API key or sign-in: the tests run with the network blocked, and `get_quota_status` costs no quota.

Source notes: [[mcp-sdk-v2-notes]] (how the server runs over stdio and how a client calls a tool).

## Steps

1. From the repository root, run:

   ```bash
   uv run python scripts/local_check.py
   ```

2. Read the report. It has one line per step, then the overall result:

   | Step | What it checks |
   |---|---|
   | 1. build | The wheel builds (`uv build`). |
   | 2. tests | The test suite passes with the network blocked. |
   | 3. server | The MCP server starts over stdio and completes the handshake. |
   | 4. tool | `get_quota_status` answers through an MCP client with `units_remaining` and `resets_at`. |

   After the first FAIL, every later step is SKIPPED and not run. Overall is PASS only if all 4 steps pass.

3. Report the result to the user: the overall result, then each step with its status and reason, in the same order.

4. If a step failed, say which one and suggest the matching first fix. Don't change code or settings unless the user asks.

   | Failed step | First thing to try |
   |---|---|
   | build | `uv sync --locked`, then check `pyproject.toml` for errors. |
   | tests | Run `uv run pytest -q` and look at the first failure. |
   | server | Run `uv run ytintel-mcp` and read the error it prints to stderr. |
   | tool | Check `get_quota_status` in `src/ytintel/server/app.py`. |

## Rules

- Run the script exactly as shown. Don't add flags: `--test-path` and `--server-command` exist only for the eval cases.
- Never ask for, set or print an API key, token or client secret. This check doesn't need them.
- Never run a step by hand to make a FAIL look like a PASS.

## Evaluation

The scripted eval cases are in `evals/evals.json` (SK-6.3). Run them with `uv run python scripts/run_local_check_evals.py` and record the table in `docs/testing/skill-evals.md` before each stage submission.
