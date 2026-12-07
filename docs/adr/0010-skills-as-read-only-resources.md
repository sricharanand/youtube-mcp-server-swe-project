# ADR-0010: Skills are exposed as read-only `skill://<name>/SKILL.md` resources

- Status: Accepted
- Date: 2026-12-03
- Deciders: Thapan K, to be reviewed by Thrissha Arcot and Sricharan Anand
- Requirements: SK-6.4, SK-6.1, IF-SW-1, TBD-14
- Sources: [[mcp-sdk-v2-notes]]

## Context
The project brief says the server offers tools, resources and Agent Skills, so a client
connected only to the server can still find the skills (SK-6.4). We needed to choose what
to expose and how, without adding tools (IF-SW-1 fixes the count at 7).

## Decision
1. Each `skills/<folder>/SKILL.md`, or `skills/<group>/<folder>/SKILL.md` for a group such as
   `skills/brain/`, is one MCP resource at `skill://<folder>/SKILL.md`,
   MIME type `text/markdown`, listed in folder-name order (the resource's `name` comes
   from the frontmatter and can differ from the folder).
2. **Read-only and nothing else.** MCP has no resource write method, and the server serves
   no other resources: nothing outside `skills/` is ever readable.
3. Files are read when the server is built, so a restart picks up edits. Nothing is
   re-read per request.
4. `name` and `description` come from the frontmatter (SK-6.1); the folder name is the
   fallback for `name` only. Without a `skills/` folder there are simply no resources.
5. Plain `TextResource`s, not the SDK's `Skills` extension: they already satisfy SK-6.4
   and keep the dependency surface small.

## Consequences
- Good: zero new tools; a content test (one resource per skill, text equals the file)
  guards drift.
- Good: no path input, so no path traversal.
- Cost: skills edited while the server runs are not picked up until restart.

## Alternatives considered
- **A `get_skill` tool.** Rejected: it would be an 8th tool (IF-SW-1).
- **The SDK `Skills` extension (`list_skills` / `get_skill`).** Deferred: more surface for
  the same result; revisit if clients start expecting it.
