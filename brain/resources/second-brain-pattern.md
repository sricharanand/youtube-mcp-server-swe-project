---
title: Second Brain Pattern (PARA + ingest/refine/query)
type: inbox-note
author: Thapan
status: proposed
created: 2026-11-09
source:
  - SDLC_and_Workflow.pdf, sections 1 and 7 (course brief)
  - https://realtonypark.github.io/2026/05/09/second-brain/
  - https://every.to/praxis/para-an-introduction-827085
requirements: [SB-1, SB-2, SB-3, SB-4, SB-5, SB-6]
---

# Second Brain Pattern (PARA + ingest/refine/query)

## Summary
A second brain is a folder of Markdown notes (an Obsidian vault) that an AI agent helps maintain. People and the agent add sources to it; the agent summarises them into short, linked notes; later the agent answers questions and drafts documents from those notes instead of re-reading the raw sources. A schema file at the repo root (for us, `AGENTS.md`) tells the agent the folder layout, note format and rules, and the agent reads it at the start of every session. Notes are sorted with Tiago Forte's PARA method, by how actionable they are. Three skills run the loop: brain-ingest adds, brain-refine tidies, brain-query reads and writes from what is there.

## Key points
- **PARA folders** (course layout, SDLC brief section 1):
  - `brain/inbox/`: new, unsorted notes. Everything brain-ingest writes lands here first.
  - `brain/projects/`: notes tied to something with a deadline (e.g. Stage 1 SRS).
  - `brain/areas/`: ongoing responsibilities with no end date (e.g. SRS conventions, quota policy).
  - `brain/resources/`: reference material on a topic (e.g. MCP, YouTube API, TF-IDF).
  - `brain/archive/`: anything inactive (finished stages, superseded notes). Archived, never deleted.
- **Entry and record files:** `brain/index.md` is the entry point and lists every note with a one-line description; `brain/log.md` gets one appended line per skill run (date, skill, who, what changed).
- **The loop:**
  1. **Ingest** (brain-ingest): take a source (web page, PDF, meeting notes), write a summary note in `inbox/` using the note template, link related notes, add it to `index.md`, append to `log.md`. Raw sources are read, never edited.
  2. **Refine** (brain-refine): move inbox notes to the right PARA folder, merge duplicates, fix broken `[[wikilinks]]`, fill missing `requirements:` tags, archive stale notes. This is the "lint" step of the original pattern.
  3. **Query** (brain-query): start from `index.md`, read only the relevant notes, answer the question or draft a document (SRS section, ADR) citing the notes it used. A substantial answer can be filed back as a new note, so the brain grows from its own use.
- **Why it beats re-reading sources:** knowledge is compiled once into small linked notes; later answers are faster, consistent, and traceable to a note.
- **Frontmatter** on every note (title, type, author, status, created, source, requirements) lets CI validate notes and lets tools build the traceability matrix automatically.

## How this applies to our project
- SB-1: every note links to other notes with `[[wikilinks]]` and lists requirement IDs in `requirements:`; issues and PRs go under Links.
- SB-2: at the end of each stage, write a review note (what worked, what did not, what to change) in `projects/`.
- SB-3: every ADR and every skill cites at least one distilled note (one that has been through refine, not an inbox note).
- SB-4: `AGENTS.md` at the repo root is our schema file: folder rules, note template, tag conventions.
- SB-5: all brain changes, including ones the agent makes, go through a pull request with review.
- SB-6: every member authors notes under their own name in `author:` and their own commits.
- These rules are the source for KB-n requirements in SRS section 6.3, and for SK-3 to SK-5 (the three brain skills) in section 4.7.
- CI should check each note's frontmatter against the template and fail on broken wikilinks (SDLC brief section 4).

## Open questions
- The course brief cites "How I Built My Second Brain with Obsidian + Claude Code" but gives no link; replace the second source above with that article once we have the URL.

## Links
- Related notes: [[mcp-architecture-overview]], [[agent-skills-format]], [[srs-conventions]]
- Issues / PRs: #
