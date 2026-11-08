# Brain Schema

Rules for every note in this vault. AI tools and humans both follow them.

## 1. Folders and note types
| Folder | type | Holds |
|---|---|---|
| inbox/ | inbox-note | New, unchecked notes from ingest |
| projects/ | project-note | Work with a deadline (a stage, a deliverable) |
| areas/ | area-note | Ongoing responsibilities (SRS conventions, testing, security) |
| resources/ | resource-note | Reference knowledge (API docs, techniques) |
| archive/ | archive-note | Inactive or replaced notes |

inbox/ is a draft area. Notes in inbox/ are never merged to main.

## 2. Frontmatter (required on every note)
title, type, author, status, created, source, requirements
- status: proposed while in inbox/ on a branch; reviewed once filed
  into its folder for the PR. The PR approval is the review.
- created: YYYY-MM-DD
- source: URL of the original material, or "team" for our own notes
- requirements: list of IDs from srs-conventions, e.g. [FR-5.3, C-2], or []
- Only .md files inside inbox/, projects/, areas/, resources/ and archive/ are notes.
SCHEMA.md, index.md, log.md and _templates/ are not notes and have no frontmatter rules.

## 3. Filenames
- lowercase-with-hyphens.md, e.g. youtube-quota-costs.md. No spaces, no dates.
- Names are unique across the whole vault, so [[youtube-quota-costs]] always finds one note.

## 4. Links (SB-1)
- Link notes with [[wikilinks]]. Every note outside inbox/ links to at least one other note.
- Requirements go in frontmatter (requirements:). Issues and PRs go in the body as #12.
- An SRS requirement cites a note only if that note has status: reviewed.

## 5. log.md
One line per change to the brain, newest at the bottom:
- YYYY-MM-DD | action | name | what changed ([[note]]) | PR #n
action is ingest, refine, query, or manual.

## 6. index.md
Sections: Projects, Areas, Resources, Archive.
Every note outside inbox/ is listed in index.md under its folder.

## 7. Templates
_templates/ holds note templates. They are not notes and are skipped by these rules.
