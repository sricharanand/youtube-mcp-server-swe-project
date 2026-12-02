# Requirements detail

Acceptance criteria, rationale and source notes that the SRS keeps out of its 15 pages (SRS section 1.2). This file starts with the error catalogue. Other sections are added as their requirements are detailed.

## Error catalogue wording (Table 4.6-A detail)

**Status:** Proposed (draft for team review). **Source note:** [[mcp-sdk-v2-notes]]. **Requirements:** IF-UI-6, IF-SW-5, QA-USE-1, SEC-6.

SRS Table 4.6-A gives each code's trigger and next step, but no "what went wrong" sentence. The messages below fill that gap. `src/ytintel/server/messages.py` must match this table exactly. A change to one is a change to both, in the same PR.

| Code | Message (what went wrong) | Next step |
|---|---|---|
| INVALID_INPUT | A parameter is missing, in the wrong format or outside its limits. | Use the accepted formats or limits shown in the details ¹ |
| RESOURCE_UNAVAILABLE | The video or channel is private, deleted or could not be found. | Try a different video or channel |
| AUTH_REQUIRED | You are not signed in, or your sign-in has expired or been revoked. | Sign in again when the browser opens |
| INSUFFICIENT_SCOPE | Your Google sign-in does not allow the access this action needs. | Confirm again and allow access |
| NO_CHANNEL | Your Google account has no YouTube channel, so a playlist cannot be created. | Create a channel, then confirm again |
| QUOTA_INSUFFICIENT | This request needs more YouTube quota than is left today. | Try after the reset time or ask for less |
| QUOTA_EXCEEDED | YouTube's daily quota for this project has run out. | Try after the reset time |
| CONFIRMATION_INVALID | The confirmation has expired, was already used, was replaced by a newer preview, was declined or is unknown. | Ask for a new preview |
| UPSTREAM_ERROR | YouTube kept failing with a server error after 3 attempts. | Try again in a few minutes |
| INTERNAL_ERROR | Something unexpected went wrong inside the server. | Try again later |

¹ The SRS cell says "Names the accepted formats or limits", which describes the step instead of giving the words. This wording is ours.

### Rules

- Messages and next steps are fixed strings with no values in them. Values the user needs (reset time, the field that failed, the accepted format) go in a separate `details` object, so the wording can be compared exactly.
- `details` keys are allow-listed: `field`, `accepted`, `limit`, `reset_at`, `requested`, `remaining`, `video_id`, `channel_id`, `sign_in_url` (the consent link of IF-UI-7, when no browser opens). Any other key is dropped. So is any value that looks like an email, OAuth token or API key (SEC-6).
- `case` (for example `expired` or `used` for CONFIRMATION_INVALID) is for logs and tests only and never reaches the user.

### Acceptance criteria

- **QA-USE-1 AC-1:** Given the catalogue, when each of the 10 codes is looked up, then each has a non-empty message and next step. (`tests/test_errors.py`)
- **IF-UI-6 AC-1:** Given any code, when an error result is built, then its message and next step equal this table exactly, in both the text and the structured content. (`tests/test_errors.py`)
- **IF-UI-6 AC-2 / SEC-6:** Given a tool that crashes with a token in the exception text, when it is called, then the result is INTERNAL_ERROR and contains neither the token, a stack trace nor the exception type. (`tests/test_errors.py`)
