---
title: YouTube OAuth 2.0 for installed apps and token lifetime
type: resource-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-09
source: https://developers.google.com/identity/protocols/oauth2/native-app
requirements: [AUTH-1, AUTH-2, AUTH-3, AUTH-4, C-4, IF-COM-3]
---

# YouTube OAuth 2.0 for installed apps and token lifetime

## Summary
Desktop apps such as our MCP server use Google's installed-app OAuth flow: the system browser, a loopback redirect and PKCE. Desktop apps are public clients that cannot keep secrets, so the client secret is not confidential. Google does not support incremental authorisation for installed apps, so a later scope request cannot be added to an earlier grant. Refresh tokens can stop working for several reasons, including expiry after 7 days when the consent screen is in Testing status for external users, and six months without use.

## Key points
- Desktop apps use the system browser and a local redirect URI. ([OAuth for Desktop Apps](https://developers.google.com/identity/protocols/oauth2/native-app))
- Desktop apps are public clients and cannot keep secrets; Google says always to use PKCE. ([OAuth for Desktop Apps](https://developers.google.com/identity/protocols/oauth2/native-app))
- The redirect is `http://127.0.0.1:port` or `http://[::1]:port`, with a listener on a random available port. ([OAuth for Desktop Apps](https://developers.google.com/identity/protocols/oauth2/native-app))
- Incremental authorization is not supported for installed apps or devices. ([OAuth for Desktop Apps](https://developers.google.com/identity/protocols/oauth2/native-app))
- The app must check which scopes the user actually granted and handle partial grants. ([OAuth for Desktop Apps, step 6](https://developers.google.com/identity/protocols/oauth2/native-app))
- Requesting fewer scopes makes consent more likely. ([OAuth for Desktop Apps](https://developers.google.com/identity/protocols/oauth2/native-app))
- With an external user type and Testing status, refresh tokens expire after 7 days, unless only name, email and profile scopes are requested. ([Refresh token expiration](https://developers.google.com/identity/protocols/oauth2#expiration))
- A refresh token also stops working if it has not been used for six months or the user revokes access. ([Refresh token expiration](https://developers.google.com/identity/protocols/oauth2#expiration))
- There is a limit of 100 refresh tokens per Google Account per OAuth client ID; beyond it the oldest token is invalidated. ([Refresh token expiration](https://developers.google.com/identity/protocols/oauth2#expiration))
- The YouTube Data API scopes are `youtube.readonly`, `youtube` and `youtube.force-ssl`. ([OAuth 2.0 scopes](https://developers.google.com/identity/protocols/oauth2/scopes))

## How this applies to our project
- Sign in with the read-only scope by default (`AUTH-1`).
- Because incremental authorisation is unavailable, `AUTH-2` is proposed as a second full authorisation request at first playlist creation. It lists every scope the server needs, replaces the stored tokens, and the server checks the granted scopes afterwards.
- Use loopback and PKCE for sign-in (`AUTH-3`, `IF-COM-3`).
- Trigger re-authorisation when a token expires or is revoked (`AUTH-4`, `C-4`).

## Links
- Related notes: [[srs-conventions]], [[youtube-quota-costs]]
- Issues / PRs: #13
