# Troubleshooting

This page explains every error the YouTube Intel MCP server can return, why it happens and how to fix it. It also covers the two questions users ask most: why sign-in stops working after a week, and when the daily quota resets.

## Reading an error

Every error has a **code**, one sentence saying what went wrong (the **message**) and one **next step** (IF-UI-6). Some errors also carry **details**, such as the field that failed or the time the quota resets. Your AI client shows the message and the next step. Errors never contain a stack trace, a token or a password (SEC-6).

An example, with made-up values:

```json
{
  "code": "QUOTA_INSUFFICIENT",
  "message": "This request needs more YouTube quota than is left today.",
  "next_step": "Try after the reset time or ask for less",
  "details": {"requested": 551, "remaining": 300, "reset_at": "2026-11-29T08:00:00Z"}
}
```

## All error codes at a glance

| Code | In short | Next step |
|---|---|---|
| [`INVALID_INPUT`](#invalid_input) | A parameter is missing or out of range | Use the accepted formats or limits shown in the details |
| [`RESOURCE_UNAVAILABLE`](#resource_unavailable) | The video or channel can't be found | Try a different video or channel |
| [`AUTH_REQUIRED`](#auth_required) | You need to sign in (again) | Sign in again when the browser opens |
| [`INSUFFICIENT_SCOPE`](#insufficient_scope) | Sign-in doesn't allow this action | Confirm again and allow access |
| [`NO_CHANNEL`](#no_channel) | Your account has no YouTube channel | Create a channel, then confirm again |
| [`QUOTA_INSUFFICIENT`](#quota_insufficient) | Not enough quota left for this request | Try after the reset time or ask for less |
| [`QUOTA_EXCEEDED`](#quota_exceeded) | YouTube says the quota has run out | Try after the reset time |
| [`CONFIRMATION_INVALID`](#confirmation_invalid) | The preview's confirmation can't be used | Ask for a new preview |
| [`UPSTREAM_ERROR`](#upstream_error) | YouTube kept failing | Try again in a few minutes |
| [`INTERNAL_ERROR`](#internal_error) | A bug in the server | Try again later |

## Error codes

### INVALID_INPUT

**You see:** "A parameter is missing, in the wrong format or outside its limits." Next step: "Use the accepted formats or limits shown in the details".

**Why it happens:** The AI client sent a tool argument the server can't accept. Every argument is checked before any YouTube call, so this error costs no quota (SEC-2). The details name the `field` and, where it applies, the `limit` or the `accepted` format. Common causes:

- `limit` above 50 or below 1. The default is 10.
- A playlist request without a topic, total minutes, maximum video length or language.
- A topic longer than 200 characters.
- Minutes that aren't whole numbers above 0.
- A period whose start date is after its end date. Dates are `YYYY-MM-DD`.
- A video or channel reference that isn't a YouTube URL, @handle or ID.

**How to fix it:** Rephrase the request with the value the details ask for. For example, ask for "the top 50 similar videos" rather than 100.

### RESOURCE_UNAVAILABLE

**You see:** "The video or channel is private, deleted or could not be found." Next step: "Try a different video or channel".

**Why it happens:** The video or channel you started from is private, has been deleted, or doesn't exist. A mistyped ID or @handle looks the same as a deleted one.

**How to fix it:** Open the link in a private browser window, signed out. If YouTube can't show it there, the server can't use it either. Pick another video or channel, or copy the link again from the YouTube page.

### AUTH_REQUIRED

**You see:** "You are not signed in, or your sign-in has expired or been revoked." Next step: "Sign in again when the browser opens".

**Why it happens:** The tool needs your YouTube data (recommendations, engagement analysis or creating a playlist), and the server has no valid sign-in. Either you haven't signed in yet, your sign-in expired (see [Signed out after 7 days](#signed-out-after-7-days)), you removed the app's access in your Google Account, or you signed out. The server makes no call for your data until you sign in again (AUTH-4).

Finding similar videos or channels and previewing a playlist don't need a sign-in, so they keep working.

**How to fix it:** Ask again. The server opens Google's sign-in page in your default browser and shows a completion page when you're done. If no browser can be opened, it gives you the sign-in link to open yourself (IF-UI-7).

### INSUFFICIENT_SCOPE

**You see:** "Your Google sign-in does not allow the access this action needs." Next step: "Confirm again and allow access".

**Why it happens:** At first sign-in the server asks only to read your YouTube data (AUTH-1). Creating a playlist needs write access too, so the first time you confirm a creation, Google asks once more (AUTH-2). If you didn't allow that access, the server can't create the playlist. It checks the access you actually granted before every call that needs it (AUTH-3).

**How to fix it:** Confirm the creation again and allow the access Google asks for. Google describes this access broadly. The server itself only ever creates **private** playlists and never changes or deletes anything already in your account (SAFE-1, SAFE-2).

### NO_CHANNEL

**You see:** "Your Google account has no YouTube channel, so a playlist cannot be created." Next step: "Create a channel, then confirm again".

**Why it happens:** YouTube keeps playlists on a channel. A Google account without a YouTube channel can watch and like videos, but can't own a playlist (FR-5.7). Nothing has been created.

**How to fix it:** Sign in to YouTube in your browser, open your profile menu and choose **Create a channel**. Then confirm again. A confirmation is valid for 10 minutes, so if creating the channel took longer, ask for a new preview first.

### QUOTA_INSUFFICIENT

**You see:** "This request needs more YouTube quota than is left today." Next step: "Try after the reset time or ask for less".

**Why it happens:** Before any YouTube call, the server estimates what the request will cost and refuses it if that's more than what's left today (AUTH-7, FR-5.8). Nothing was spent on the refused request. The details show what was `requested`, what is `remaining` and when the quota resets (`reset_at`).

The daily allowance has two parts: 100 searches and 10,000 units for everything else. Finding videos for a playlist uses up to 3 searches. Creating a playlist costs 1 unit to check your channel, 50 units for the playlist and 50 units for each video added, so a 10-video playlist costs 551 units.

**How to fix it:** Ask for less, for example a shorter playlist or fewer results, or try again after the reset (see [When does my quota reset?](#when-does-my-quota-reset)). You can ask "how much quota is left?" at any time. Checking costs no quota.

### QUOTA_EXCEEDED

**You see:** "YouTube's daily quota for this project has run out." Next step: "Try after the reset time".

**Why it happens:** YouTube itself refused the call because the project's daily quota is used up (AUTH-8). This can happen even when the server's own count says quota is left, for example when the same Google Cloud project is also used by another app or another copy of the server. The server doesn't retry, because retrying would only fail again.

**How to fix it:** Wait for the reset (see [When does my quota reset?](#when-does-my-quota-reset)). If it happens often, give this server a Google Cloud project of its own.

### CONFIRMATION_INVALID

**You see:** "The confirmation has expired, was already used, was replaced by a newer preview, was declined or is unknown." Next step: "Ask for a new preview".

**Why it happens:** A playlist is only created from the preview you were shown. Each preview comes with a confirmation that works **once**, for **10 minutes**, and only for that preview's exact videos and order (SEC-4). It stops working when:

- more than 10 minutes have passed since the preview;
- it was already used to create a playlist;
- a newer preview was made, which replaces the older one;
- the server doesn't recognise it, for example because the AI client changed it;
- your AI client asked you "Create a private YouTube playlist…?" and you declined or closed the question, or the answer didn't come back as a plain yes. Some clients close such questions on their own without showing them. Confirming in the chat does not get around this, so use another AI client to create the playlist.
- you answered the question after the server was restarted. Ask for a new preview.

Nothing has been created.

**How to fix it:** Ask for a new preview, check it, and confirm within 10 minutes.

### UPSTREAM_ERROR

**You see:** "YouTube kept failing with a server error after 3 attempts." Next step: "Try again in a few minutes".

**Why it happens:** YouTube returned a server error. The server retried with increasing pauses, 3 attempts in total, and YouTube still failed (QA-REL-1). This is a problem on YouTube's side, not with your request.

The server never retries a **write**. If adding a video fails after the playlist has been created, the server doesn't report an error. Instead it lists which videos were added and which failed, and leaves the private playlist as it is (SAFE-4).

**How to fix it:** Wait a few minutes and ask again. If a playlist was created with some videos missing, you can add them yourself on YouTube.

### INTERNAL_ERROR

**You see:** "Something unexpected went wrong inside the server." Next step: "Try again later".

**Why it happens:** Usually a bug in the server. The details of the failure are written to the server's log (standard error), never to the answer.

One known cause that isn't a bug: the server isn't set up yet. Finding similar videos or channels and previewing a playlist need a YouTube API key, and signing in needs the OAuth client file from Google Cloud. If either is missing, the server currently reports `INTERNAL_ERROR`.

**How to fix it:** First check the configuration: `youtube_api_key` and `client_secret_path` in `config.toml` in the app's config folder, or the environment variables `YTINTEL_YOUTUBE_API_KEY` and `YTINTEL_CLIENT_SECRET_PATH`. Keep both outside any git repository; the server refuses paths inside one. Otherwise, try again. If it keeps happening, report it to the team with what you asked, the time, and the matching lines from your AI client's MCP server log. The log shouldn't contain tokens or keys (SEC-6), but check it before sharing.

## Signed out after 7 days

**Symptom:** About a week after you signed in, recommendations, engagement analysis and creating playlists start failing with [`AUTH_REQUIRED`](#auth_required). Finding similar videos or channels still works.

**Why:** The project's Google sign-in runs in Google's **Testing** mode. In Testing mode, Google ends every sign-in after **7 days** (C-4). This isn't a fault in the server, and your data and settings are unaffected.

**Fix:** Sign in again when the browser opens. It takes a few seconds, and you'll need to repeat it about once a week. Ending the 7-day limit would mean putting the app through Google's verification, which is outside this project.

If Google shows "Access blocked" instead of the sign-in page, your Google account isn't on the project's list of test users. Ask the person who set up the Google Cloud project to add it.

## When does my quota reset?

Both parts of the daily quota, the 100 searches and the 10,000 units, reset at **midnight Pacific Time** (C-2, IF-SW-7). The server counts every call it makes and starts both counts again at that moment.

| Pacific Time in effect | Reset in UTC | Reset in India (IST) |
|---|---|---|
| Standard time, early November to mid-March | 08:00 | 13:30 |
| Daylight time, mid-March to early November | 07:00 | 12:30 |

To see exactly how much is left and when it resets, ask "how much quota is left?". Quota errors also give the reset time in their details (`reset_at`, in UTC).
