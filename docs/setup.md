# Setup

How to install the YouTube Intel MCP server and connect it to an AI client.

The Google Cloud project, OAuth consent screen, API key and configuration sections are added with #89. Until then, this page covers connecting Claude Desktop, which is all the walking skeleton (`get_quota_status`) needs.

## Requirements

- [uv](https://docs.astral.sh/uv/). It installs the right Python version for you.
- A clone of this repository.

From the repository folder, run `uv sync` once.

## Connect Claude Desktop

The server talks to its client over standard input and output (stdio). Claude Desktop starts it as a subprocess, so there is no port or URL to set.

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

## Check that it works

Ask Claude: **"How much YouTube quota is left?"** Claude calls `get_quota_status` and answers with the searches and units used and left, and the reset time. Checking costs no quota.

While the walking skeleton is in progress, the numbers are placeholders, and the answer says so.

If the server doesn't appear, open **Settings → Developer** in Claude Desktop. It shows the server's status and a link to its log. The server writes its log to standard error, and only MCP messages to standard output (IF-COM-1).

To start the server by hand, run `uv run python -m ytintel` in the repository folder. It prints nothing and waits for an MCP client on standard input. Press Ctrl+C to stop it.
