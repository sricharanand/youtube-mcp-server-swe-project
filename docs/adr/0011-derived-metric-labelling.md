# ADR-0011: Labelling our own numbers, and where the YouTube notice lives (closes TBD-15)

- Status: Proposed
- Date: 2026-11-29
- Deciders: Thrissha Arcot (to be reviewed by Thapan K and Sricharan Anand)
- Requirements: LEG-1, LEG-5, LEG-6, IF-UI-1, IF-UI-3, SEC-5, FR-1.3, FR-2.3, FR-4.1
- Sources: [[youtube-api-services-terms]], [[youtube-quota-costs]]

## Context

Almost every number this system shows is one we invented. A similarity score of 0.82, a
channel's "category mix", the monthly trend of a user's likes, the duration histogram:
none of these come from YouTube, and none would be recognised by YouTube. The only
figures we pass through unchanged are subscriber and video counts.

YouTube's Developer Policies require that data from the API is attributed, and that
metrics calculated from it are not presented as YouTube's own. TBD-15 asks the narrower
question LEG-6 leaves open: is a notice in the documentation enough, or must the notice
appear in every response?

The cost of getting this wrong in the other direction is real too. A notice repeated in
every tool result is text the model will read out to the user on every call, and it
competes for the 3-sentence summary that IF-UI-1 allows.

## Decision

1. **A derived number is labelled where it is defined, not where it is shown.** Every
   score, count and histogram we compute is described in `docs/tools.md` (generated from
   the output schemas) as calculated by this application, with the formula's requirement
   ID. The field descriptions in `server/outputs.py` are the single place this wording
   lives, so the schema, the documentation and the published tool metadata cannot
   disagree.
2. **The attribution notice lives in the user documentation** — `README.md`,
   `docs/setup.md` and `docs/privacy.md` — which states that the application uses YouTube
   API Services, links YouTube's Terms of Service and Google's Privacy Policy, lists the
   stored data and links Google's access-revocation page (LEG-6). This answers TBD-15:
   a documentation notice, not a per-response one.
3. **Pass-through figures are named as YouTube's.** Subscriber count and video count come
   from the API unchanged and are described as YouTube's own figures, including that
   subscriber counts are rounded by YouTube and may be hidden.
4. **No derived number is presented as a YouTube ranking.** Summaries say "similar by
   our score", never "YouTube says". `find_similar_videos` does not claim to reproduce
   YouTube's related videos, which the API does not expose at all.
5. **The scores stay in the structured content**, outside the `untrusted` object, because
   they are ours and contain no text written by anyone else (SEC-5).

## Consequences

- Good: one sentence per field, written once, visible in the schemas, in `tools.md` and
  in the tool metadata a client shows.
- Good: the 3-sentence summary stays about the user's question.
- Cost: a client that shows only the summary and never the documentation never sees the
  notice. We accept this: the MCP client is the user interface, we do not control its
  presentation, and the policy's attribution duty falls on the application's
  documentation.
- Risk: if the project is ever published beyond the course, this should be revisited
  with the policy text in hand rather than inherited from this ADR.
- Follow-up: the wording has to be added to the field descriptions in `server/outputs.py`
  (`@SapphireGaze21`'s file, with the
  output models of #71) and the page regenerated. The schemas themselves do not change
  shape, so no client breaks.

## Alternatives considered

- **A notice in every tool result**, as a fourth summary sentence or an extra field.
  Safest reading of the policy, but it pushes a legal sentence into every answer the user
  reads, and IF-UI-1 gives us three sentences for the answer itself. Rejected as
  disproportionate for a locally run application whose documentation the user has already
  followed to install it.
- **A notice only in the README.** Less work, but a user who reaches `setup.md` or
  `privacy.md` first never sees it, and LEG-6 names the user documentation, not one file.
- **Prefixing every derived field name** (`our_score`, `our_category_mix`). Unambiguous,
  but ugly in every schema and every client, and it still needs a sentence to say what
  the number means.
