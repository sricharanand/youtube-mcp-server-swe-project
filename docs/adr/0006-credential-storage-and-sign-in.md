# ADR-0006: Sign-in on a stdio server, and where the token is kept

- Status: Proposed
- Date: 2026-11-29
- Deciders: Thrissha Arcot (to be reviewed by Thapan K)
- Requirements: AUTH-1, AUTH-2, AUTH-3, AUTH-4, IF-COM-1, IF-COM-3, IF-UI-7, SEC-1, SEC-6, LEG-4
- Sources: [[oauth-on-stdio-spike]], [[youtube-oauth-installed-app]], [[youtube-api-services-terms]]

## Context
The server speaks JSON-RPC on stdout, so one stray print breaks the connection.
Spike S1 found that google-auth-oauthlib's `run_local_server` prints the sign-in
URL to stdout, waits forever by default and logs the redirect request, with the
authorization code, at INFO. Installed apps get no incremental authorisation, so
adding write access means asking for every scope again. In Testing mode a refresh
token lasts 7 days.

## Decision
1. We use the library to build the authorisation URL (with PKCE) and to exchange
   the code, but run our own listener on 127.0.0.1 and a random port. It writes
   nothing, answers 404 to anything that is not Google's redirect, checks
   `state`, and closes after the redirect or 5 minutes.
2. First sign-in asks for `youtube.readonly` only. The first creation without
   write access asks once for `youtube.readonly` and `youtube.force-ssl` and
   replaces the stored token. The scopes granted are checked before each call.
3. A revoked or expired refresh token (`invalid_grant`) is deleted and the call
   returns `AUTH_REQUIRED` with no data call; the next request opens the browser
   again. A network or server error keeps the token and returns
   `UPSTREAM_ERROR`.
4. If no browser can be opened, the tool returns `AUTH_REQUIRED` with the link in
   `details.sign_in_url`, and the listener keeps waiting in a background daemon
   thread. At most one sign-in is pending: a repeat call returns the same link.
5. Only the refresh token and the granted scopes are stored, in the operating
   system's credential store through `keyring`. There is no file fallback. With
   no usable store, a call that needs sign-in returns `INTERNAL_ERROR`
   (`keyring_unavailable`) and the log says which stores work. Public reads use
   the API key and keep working.
6. Libraries that log tokens are held at WARNING, and every log line is redacted.
7. Sign-out revokes the token at Google, then deletes it and the database.

## Consequences
- Good: nothing reaches stdout, and the authorization code is not logged.
  Measured on 2026-11-29 against live Google, with file descriptor 1 captured
  for the whole flow: 0 bytes on stdout, 7 log lines, none holding the code,
  the refresh token or the client secret.
- Good: no secret is ever written to a file by this server.
- Cost: about 60 lines of our own listener code to test and maintain.
- Cost: a machine with no credential store (for example a headless Linux box)
  cannot sign in. SEC-1 allows an encrypted file; we cut it for this release.
- Cost: the access token is not stored, so each server start refreshes once.
- Risk (open, #26): a real consent round trip took **51.9 seconds**, and a
  first-time user will take longer. We have not yet tested whether Claude
  Desktop or VS Code give up on a tool call that waits that long. If either
  does, step 4's background wait becomes the path for *every* sign-in, not only
  the no-browser one: the tool returns AUTH_REQUIRED with the link at once and
  the user calls it again once they have consented.

## Alternatives considered
- `run_local_server` with `authorization_prompt_message=None`: silent on stdout,
  but gives no way to hand the link to the user without a browser, and still logs
  the code.
- Redirecting stdout around `run_local_server`: affects the whole process,
  including the thread writing MCP responses.
- Encrypted file in the data folder: the key has to live somewhere on the same
  disk, and it is more code to get right.
