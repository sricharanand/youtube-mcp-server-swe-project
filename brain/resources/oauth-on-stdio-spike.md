---
title: OAuth sign-in on a stdio server (Spike S1)
type: resource-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-27
source: team
requirements: [IF-COM-1, IF-COM-3, IF-UI-7, AUTH-1, AUTH-3, SEC-6]
---

# OAuth sign-in on a stdio server (Spike S1)

## Summary
`InstalledAppFlow.run_local_server` from google-auth-oauthlib 1.5.0 is usable from a stdio server, but not with its defaults. It prints the sign-in URL to stdout, waits forever, and logs the redirect request, including the authorization code, at INFO level. How MCP clients treat a tool call that waits minutes for consent is not tested yet.

## Key points
Run locally against a fake client with the token exchange blocked (Windows, Python 3.12):

- The default `authorization_prompt_message` is written with `print()` to **stdout**. Passing `None` writes nothing.
- A custom object whose `.format(url=...)` captures the URL and returns `""` still writes a newline to stdout.
- `timeout_seconds` defaults to `None` (no timeout). With a value it raises `WSGITimeoutError`, a subclass of `AttributeError`.
- Catch it by name (`from google_auth_oauthlib.flow import WSGITimeoutError`), never as `AttributeError`, which would also swallow real bugs.
- With `host="127.0.0.1"` and `port=0`, the listening socket is bound to 127.0.0.1 and the redirect URI uses 127.0.0.1.
- A callback with the wrong `state` raises `MismatchingStateError`.
- The authorization URL carries `code_challenge_method=S256` (PKCE is on by default).
- The logger `google_auth_oauthlib.flow` records `GET /?code=...` at INFO. `MCPServer` sends root INFO logs to stderr, so the code would reach the client's log file.
- With the token endpoint faked and every logger at DEBUG, `requests_oauthlib.oauth2_session` records the authorization code, access token and refresh token at DEBUG.
- In the same run, `oauthlib` and `google.auth` logged none of the planted values. Token refresh was **not** exercised.

Read in the library source, not run:

- The server handles exactly one request, so a stray request to the port uses it up.
- The browser is opened before the prompt; if no browser exists, `webbrowser` raises before the URL is shown.

## How this applies to our project
- Call with `host="127.0.0.1"`, `port=0`, `authorization_prompt_message=None`, `timeout_seconds=300`.
- Before any sign-in, set the loggers `google_auth_oauthlib`, `requests_oauthlib`, `oauthlib` and `google.auth` to WARNING, whatever the app's log level, and redact as a backstop (`SEC-6`). Test with a planted code and planted tokens.
- `IF-UI-7` AC-2 needs the URL when no browser opens. Candidate: capture it with the object above inside `contextlib.redirect_stdout(sys.stderr)`. Check this against the MCP transport before relying on it: `redirect_stdout` replaces `sys.stdout` for the whole process, so it also affects other threads, including anything writing responses while sign-in waits.
- Add a test that fails on any non-JSON-RPC stdout line during sign-in (`IF-COM-1`).

## Open
- Do Claude Desktop and VS Code time out a tool call that waits about 2 minutes? If so, return `AUTH_REQUIRED` at once and finish sign-in in a background thread (plan risk R1).
- Real consent round trip with a test account.

## Links
- Related notes: [[youtube-oauth-installed-app]], [[mcp-sdk-v2-notes]]
- Issues / PRs: #26, #102
