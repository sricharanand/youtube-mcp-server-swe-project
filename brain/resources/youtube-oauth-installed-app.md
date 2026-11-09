---
title: YouTube OAuth 2.0 for installed apps and token lifetime
type: resource-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-09
source: https://developers.google.com/youtube/v3/live/guides/auth/installed-apps
requirements: [AUTH-1, AUTH-2, AUTH-3, AUTH-4, C-4, IF-COM-3]
---

# YouTube OAuth 2.0 for installed apps and token lifetime

## Summary
Installed desktop apps use the system browser and a local loopback redirect, with PKCE supported by Google. Because these apps cannot keep secrets, their client secret is not confidential. YouTube Data API scopes range from read-only access to account management and management of videos, ratings, comments, and captions. Refresh-token lifetime depends on consent-screen status and use: Testing refresh tokens expire after 7 days, while production tokens generally last until revoked or about six months of non-use.

## Key points
- Installed desktop apps use the system browser and a local redirect URI.
- Installed apps cannot keep secrets, so the client secret must not be treated as confidential.
- Google supports PKCE for the installed-app flow.
- The redirect uses `http://127.0.0.1:port` or `[::1]`, with a listener on a random free port.
- YouTube Data API scopes include `youtube.readonly`, `youtube`, and `youtube.force-ssl`.
- Requesting fewer scopes makes users more likely to consent.
- In Testing status for an External user type, refresh tokens expire after 7 days and only listed test users, up to 100, can sign in.
- In production, refresh tokens generally last until revoked or about six months of non-use.
- Incremental authorisation allows an app to request extra scopes later when needed.

## How this applies to our project
- Use a read-only scope by default (`AUTH-1`) and request a write scope only when first needed (`AUTH-2`).
- Use loopback and PKCE for sign-in (`AUTH-3`, `IF-COM-3`).
- Trigger re-authorisation when a token expires or is revoked (`AUTH-4`, `C-4`).
- Confirm which write scope, `youtube` or `youtube.force-ssl`, `playlists.insert` accepts. Owner: Thrissha.
- Confirm whether the team will remain in Testing mode for the demo and therefore have 7-day refresh-token expiry. Owner: Thrissha.

## Links
- Related notes: [[srs-conventions]], [[youtube-quota-costs]]
- Issues / PRs: #13
