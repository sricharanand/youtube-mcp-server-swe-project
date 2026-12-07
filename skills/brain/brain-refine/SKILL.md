---
name: brain-refine
description: Tidies the team's Obsidian brain vault. Moves notes from brain/inbox/ into their PARA folders, merges duplicate notes, fixes broken [[wikilinks]], adds missing requirement tags, then lists every change and logs the run. Use after brain-ingest has added notes, before a stage submission, or whenever the vault has unsorted notes or broken links.
---

# brain-refine

Distils raw notes into the PARA structure. It never deletes anything.
Background: [[second-brain-pattern]].

## When to use
- `brain/inbox/` has notes waiting.
- `validate_brain.py` or a reviewer reports a broken wikilink.
- Two notes cover the same source or topic.

## Hard rules
1. **Never delete a note** (SK-4.2). A merged or outdated note moves to `brain/archive/`, and every link to it is updated to point at the surviving note.
2. Change only files inside `brain/`. Do not edit anything outside the vault.
3. Do not run any git command. Changes reach `main` through a reviewed pull request (SB-5), so a person reviews what you did.
4. Never invent content. Add a requirement tag only when the note's own text names that requirement ID. Do not change a note's `status` field; the reviewer decides that in the pull request.
5. If you are not sure where a note belongs or what a broken link should point to, leave it as it is and list it under "Needs a human".

## Steps
1. Read `brain/index.md`, then list `brain/inbox/` and the other PARA folders.
2. **Move inbox notes.** For each note in `brain/inbox/`, choose its folder from its `type` and content:
   - `projects/`: work with a deadline (stage review notes, drafts of deliverables)
   - `areas/`: ongoing responsibilities and team conventions
   - `resources/`: reference and research material
   - `archive/`: inactive material
3. **Merge duplicates.** Two notes are duplicates if they share the same `source` or cover the same topic. Merge them into one note in its PARA folder, keeping every unique fact and the union of their links, requirement IDs, issues and PRs. Move the other note to `brain/archive/`.
4. **Fix broken wikilinks.** For each `[[link]]` with no matching note: if a note was renamed or merged, point the link at it; otherwise leave it and report it.
5. **Add missing requirement tags** to the `requirements` field, only as described in rule 4.
6. Keep `brain/index.md` consistent with every note's new location (each note listed exactly once).
7. Append one line to `brain/log.md`, in the same format as the existing lines, summarising the run.
8. Print the report below.

## Report
- Moved: `note` from inbox to `folder` (one line each)
- Merged: `kept` absorbed `archived`
- Links fixed: `[[old]]` to `[[new]]` in `note`
- Tags added: IDs in `note`
- Needs a human: anything left untouched, with the reason
- If nothing needed doing, say "No changes were needed." and change only `brain/log.md`.
