# ADR-0007: Quota ledger, pre-flight reservation, and the Pacific-midnight reset

- Status: Proposed
- Date: 2026-11-29
- Deciders: Thrissha Arcot (to be reviewed by Sricharan Anand and Thapan K)
- Requirements: IF-SW-7, IF-SW-8, AUTH-6, AUTH-7, DATA-5, PERF-2, C-2, C-3
- Sources: [[youtube-quota-costs]], [[youtube-api-error-reasons]]

## Context

One Google Cloud project serves the whole team: 10,000 units a day for everything
except `search.list`, which has its own bucket of 100 calls, both resetting at midnight
Pacific Time (C-2). We may not create more projects to get more quota (C-3). Google
charges for failed calls as well as successful ones, and tells us we are out only by
refusing a call we have already decided to make.

AUTH-7 therefore requires the cost of a whole workflow to be estimated *before* the
first call, and the request refused with `QUOTA_INSUFFICIENT` if it does not fit. That is
only possible if every workflow has a finite worst case, which the paginated reads of
the user's own activity do not have on their own: a user with 4,000 liked videos would
otherwise cost 80 units to analyse, and we would not know until we had spent them.

## Decision

1. **Every call is recorded, successful or not**, in a `quota_ledger` table in the local
   SQLite database (IF-SW-7, IF-SW-8), with the tool it was made for, the API method, the
   bucket, the cost and the outcome. No personal data (DATA-5). Entries are deleted after
   30 days.
2. **The two buckets are counted separately**, because they are separate at Google. A
   workflow can fail pre-flight on searches while having thousands of units left.
3. **The day is computed, not stored.** The quota day is derived from each entry's UTC
   timestamp with `zoneinfo("America/Los_Angeles")`, so a daylight-saving change cannot
   leave a stale day label behind, and the reset follows Google's. This needs the `tzdata`
   package on Windows, which has no system time zone database.
4. **Pre-flight reserves, it does not merely check.** `try_reserve` writes a reservation
   in one `BEGIN IMMEDIATE` transaction, so two tool calls racing for the last of the
   quota cannot both pass. The reservation returns an ID; each recorded call is drawn out
   of that hold rather than added on top of it; the unused remainder is released in a
   `finally`.
5. **A lost reservation expires after 15 minutes.** A process killed mid-call cannot hold
   quota for the rest of the day. 15 minutes is longer than any workflow and short enough
   that a crash costs at most one workflow's worth of head room.
6. **The estimate is the worst case, and the worst case is bounded by page caps** in
   `cost_model.py`: at most 4 pages of liked videos, 4 pages of subscriptions, and 5
   playlists at 1 page each. Without a cap there is no worst case, and without a worst
   case there is no honest pre-flight.
7. **`get_quota_status` costs nothing** (AUTH-6): it reads the ledger, never Google.

## Consequences

- Good: a workflow either runs or is refused before it spends anything, which is what
  AUTH-7 asks for, and the refusal can say how much was needed and when it resets.
- Good: the ledger is the only place quota is counted, so `ytintel quota`, the tool and
  the pre-flight all agree.
- Cost: the estimate is pessimistic by design. A `find_similar_videos` run reserves 3
  searches and 5 units but, measured against the live API, really spends 2 and 3. Under
  pressure near the end of the day we will refuse some workflows that would have fitted.
- Cost: the counts are per computer. Three of us share one project's quota and no ledger
  sees the others, so `ytintel quota` can say 98 searches are left while the project has
  none. Correct accounting would need a shared service, which this project does not have.
- Risk: a tool call that is not wrapped in the call context records its cost outside the
  reservation, double-counting it. The composition root must wrap every tool call.

## Alternatives considered

- **Check without reserving.** Simpler, but two concurrent calls both see enough quota
  and both proceed. The window is small and the failure is a Google refusal mid-workflow,
  which is exactly what AUTH-7 exists to prevent.
- **Count from Google rather than locally.** The API exposes no quota-remaining endpoint,
  so there is nothing to read.
- **Store the Pacific day as a column** (as the architecture document's ER diagram
  suggests). It makes the daily query trivial, but a row's day label and its timestamp can
  then disagree, and nothing in the schema stops it.
- **No page caps, and a running check between pages.** Honest about cost, but it spends
  quota before discovering the request was too expensive, and the user gets a partial
  answer rather than a clear refusal.
