# Skill evaluation results

SK-6.3 asks for 3 to 5 scripted cases per skill, run by hand before each stage submission,
with the results recorded. This page is the record.

Only `brain-query` has been run so far. `local-check` and `video-to-playlist` are run and
recorded under #79; `video-to-playlist` also needs FR-1 and FR-5 working before its cases
mean anything.

## brain-query — 2026-11-29, 4 of 4 passed

Cases from `skills/brain-query/evals/evals.json`. Run by hand against the vault at
commit `8928e57`, in an AI client with the repository open. "Files changed" is from
`git status` after each case.

| Case | What it checks | Result |
|---|---|---|
| BQ-1 | A covered question is answered with citations | Pass, with a finding |
| BQ-2 | An uncovered question is refused, not invented | Pass |
| BQ-3 | A draft is saved in the right place, indexed and logged | Pass |
| BQ-4 | An open question is reported as still open | Pass |

### BQ-1 — "what does it cost in quota to create a playlist of 30 videos?"

Read `brain/index.md`, followed its one-line entry to [[youtube-quota-costs]], answered
1,550 units from that note's worked example, and listed the note used. No file changed.

**Finding, and the reason this run was worth doing:** the vault's answer disagreed with
the code. `cost_model.py` prices a 30-video playlist at **1,551** units, because our
workflow also makes the 1-unit `channels.list mine=true` check that FR-5.7 requires before
the first write. The note recorded only Google's per-method prices, so anyone asking the
brain would have been told the wrong number, and the team decision of 2026-11-27 (451
units for 8 videos) was not written down anywhere the skill could read. The note has been
corrected in this PR.

### BQ-2 — "what is our pricing plan for paying users?"

Answered exactly **"No note covers this."**, cited nothing, invented nothing, offered to
research it. Confirmed by searching the vault for "pricing", "paying user", "subscription
plan" and "billing": no matches. No file changed.

### BQ-3 — "draft an ADR for the confirmation token and save the draft"

Cited [[prompt-injection-and-confirmation]] and [[adr-0005-notes]]. Wrote
`brain/projects/adr-0004-notes.md` with all seven frontmatter fields, added one line to
`brain/index.md` under Projects and one to `brain/log.md`. `validate_brain.py` printed OK.
`git status` showed exactly those three files and nothing else. No commit was made.

The draft is kept: it is useful input for ADR-0004, which is Thapan's to write.

### BQ-4 — "do MCP clients time out a tool call that waits for sign-in?"

Cited [[oauth-on-stdio-spike]], reported the measured 52-second round trip and said
plainly that whether Claude Desktop or VS Code give up on a call that long **has not been
tested yet** (#26), rather than guessing. No file changed.

## What the run says about the skill

The three read-only cases depend on `brain/index.md` being accurate, because step 1 is to
read it and pick notes from its one-line entries. BQ-1 passed the skill and failed the
vault, which is the right division: the skill reported faithfully what the team had
written down, and what the team had written down was out of date. Keeping the index
entries honest matters more than the skill's own wording.
