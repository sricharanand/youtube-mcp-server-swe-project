# Privacy

What the YouTube Intel MCP server reads, what it keeps, and how to remove it.

This application **uses YouTube API Services**. By using it you agree to be bound by the [YouTube Terms of Service](https://www.youtube.com/t/terms). Google's handling of your data is described in the [Google Privacy Policy](https://policies.google.com/privacy).

The server runs on your own computer. It has no server of its own, collects no analytics and sends nothing to the project team. It contacts only Google's sign-in, token and YouTube Data API hosts.

## What it reads

| Data | When | Needs sign-in |
|---|---|---|
| Public video, channel and category details | Finding similar videos or channels, previewing a playlist | No, uses an API key |
| Your liked videos, playlists and subscriptions | Recommendations and engagement analysis | Yes, read-only access |
| Whether your account has a channel; creating a private playlist | Only after you confirm a preview | Yes, write access, asked for the first time you create |

The server cannot read your watch history: the API does not offer it. It never changes or deletes anything already in your account.

Your AI client receives the results of each request, including titles of videos from your own activity. What the client and its model provider do with them is covered by their privacy terms, not this document.

## What it stores on your computer

| What | Where | How long |
|---|---|---|
| Public video, channel and category details | `ytintel.db` in the app's data folder | Up to 24 hours |
| Pending playlist previews: video IDs, title, and a hash of the confirmation (never the confirmation itself) | `ytintel.db` | Until 24 hours after use or expiry |
| Quota ledger: time, tool, API method, cost, success. No personal data | `ytintel.db` | 30 days |
| Sign-in refresh token and the access you granted | Your operating system's credential store | Until you sign out |

Your likes, playlists and subscriptions are held in memory only while one request is being answered. They are never written to disk or to logs.

Expired entries are no longer used after the times above. They are removed from the file when the server cleans up at start, so an entry can stay on disk until the server next starts.

Logs go to your AI client's server log. They contain the tool name, quota cost, duration and outcome, and never tokens, keys or email addresses.

## Sign out and delete your data

Close your AI client, then run this in the project folder:

```bash
uv run ytintel auth logout
```

It revokes the server's access at Google, deletes the stored sign-in and deletes the local database. Data held by YouTube, including playlists you created, is not affected.

You can also remove access at any time on [Google's account permissions page](https://myaccount.google.com/permissions). If you do that instead, the server deletes the stored sign-in the next time Google rejects it; run the command above to delete the local database.

Your configuration file and OAuth client file are yours. The server does not delete them.

## Scores and statistics

Similarity scores, rankings and activity statistics are **calculated by this system from YouTube metadata. They are not provided or endorsed by YouTube.**
