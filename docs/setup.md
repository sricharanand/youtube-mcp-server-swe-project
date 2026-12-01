# Setup

How to install the YouTube Intel MCP server and connect it to an AI client.

Do the steps in order. Finding similar videos needs steps 1, 2, 4 and 5; your own activity and playlist creation also need step 3. By using this application you agree to the [YouTube Terms of Service](https://www.youtube.com/t/terms); [privacy](privacy.md) says what it stores.

## Requirements

- [uv](https://docs.astral.sh/uv/). It installs the right Python version for you.
- A clone of this repository.

From the repository folder, run `uv sync` once. A clone inside a synced folder such as OneDrive can fail with "Access is denied"; keep it outside.

## 1. Create the Google Cloud project

One project is enough for the whole team. Don't create extra projects to get more quota.

1. In the [Google Cloud Console](https://console.cloud.google.com/), create a project.
2. Open **APIs & Services → Library**, find **YouTube Data API v3** and enable it.

## 2. Create an API key

1. **APIs & Services → Credentials → Create credentials → API key.**
2. Edit the key and restrict it to **YouTube Data API v3**.

Treat the key like a password. Never commit it or paste it into an issue or a chat.

## 3. Set up sign-in (OAuth)

1. Open the **OAuth consent screen** (called **Google Auth Platform** in newer consoles). Choose the **External** user type and leave the publishing status as **Testing**.
2. Add the scopes `youtube.readonly` and `youtube.force-ssl`.
3. Under **Test users**, add every Google account that will sign in. Others get "Access blocked".
4. **Credentials → Create credentials → OAuth client ID → Desktop app.** Download the JSON file and keep it outside any git repository.

In Testing mode a sign-in lasts 7 days, after which you sign in again.

## 4. Configure the server

Create `config.toml` in the app's config folder:

| System | File |
|---|---|
| Windows | `%LOCALAPPDATA%\ytintel\config.toml` |
| macOS | `~/Library/Application Support/ytintel/config.toml` |
| Linux | `~/.config/ytintel/config.toml` |

```toml
youtube_api_key = "your-api-key"
client_secret_path = "/absolute/path/to/client_secret.json"
```

On Windows, write paths with forward slashes or in single quotes, for example `'C:\Users\you\secrets\client_secret.json'`.

Each setting can also be an environment variable, which wins over the file: `YTINTEL_YOUTUBE_API_KEY`, `YTINTEL_CLIENT_SECRET_PATH`, `YTINTEL_DATA_DIR`, `YTINTEL_LOG_LEVEL`. `YTINTEL_CONFIG_FILE` points at a different config file. The server refuses paths inside a git repository.

Sign-in needs your operating system's credential store: Windows Credential Manager, macOS Keychain, or a Secret Service such as GNOME Keyring on Linux.

## 5. Connect your AI client

The server talks to its client over standard input and output (stdio). The client starts it as a subprocess, so there is no port or URL to set.

### Claude Desktop

1. Open Claude Desktop's configuration file. In Claude Desktop, choose **Settings → Developer → Edit Config**, or open it directly:
   - macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`
2. Add the server under `mcpServers`. Replace the two paths with your own:

   ```json
   {
     "mcpServers": {
       "ytintel": {
         "command": "/ABSOLUTE/PATH/TO/uv",
         "args": [
           "--directory",
           "/ABSOLUTE/PATH/TO/youtube-mcp-server-swe-project",
           "run",
           "ytintel-mcp"
         ]
       }
     }
   }
   ```

   - `command`: the full path to `uv`. Find it with `which uv` on macOS and Linux, or `where uv` on Windows. Claude Desktop doesn't always see your shell's `PATH`, so a bare `uv` may not be found.
   - `--directory`: the full path to your clone. On Windows, write backslashes as `\\`, for example `"C:\\Users\\you\\youtube-mcp-server-swe-project"`. Spaces in a path are fine: keep the whole path as one string, with no extra quotes inside it.
   - If the file already has an `mcpServers` section, add the `ytintel` entry to it rather than a second section.
3. Quit Claude Desktop completely and start it again. It reads the file only at startup.

### VS Code with GitHub Copilot

Create `.vscode/mcp.json` in your workspace (`.vscode/` is ignored by git):

```json
{
  "servers": {
    "ytintel": {
      "type": "stdio",
      "command": "uv",
      "args": [
        "--directory",
        "/ABSOLUTE/PATH/TO/youtube-mcp-server-swe-project",
        "run",
        "ytintel-mcp"
      ]
    }
  }
}
```

## Check that it works

Ask your AI client: **"How much YouTube quota is left?"** It calls `get_quota_status` and answers with the searches and units used and left, and the reset time. Checking costs no quota.

While the walking skeleton is in progress, the numbers are placeholders, and the answer says so.

If the server doesn't appear in Claude Desktop, open **Settings → Developer**. It shows the server's status and a link to its log. The server writes its log to standard error, and only MCP messages to standard output (IF-COM-1).

To start the server by hand, run `uv run python -m ytintel` in the repository folder. It prints nothing and waits for an MCP client on standard input. Press Ctrl+C to stop it.

## Account commands

These commands arrive with #133 and are not available until it merges.

```bash
uv run ytintel auth login            # sign in now (add --write to allow playlist creation)
uv run ytintel auth status           # whether a sign-in is stored, and what it allows
uv run ytintel quota                 # searches and units used and left on this computer
uv run ytintel auth logout           # revoke access, delete the sign-in and local data
```

Signing in here first is worth doing before a demo. Consent takes about a minute, and an
AI client may give up on a tool call that waits that long; once the sign-in is stored, the
tools use it straight away.
