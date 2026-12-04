# ADR-0008: Fixtures by record and replay, scrubbed, with the network blocked in CI

- Status: Proposed
- Date: 2026-11-29
- Deciders: Thrissha Arcot (to be reviewed by Sricharan Anand and Thapan K)
- Requirements: TQ-5, SEC-8, LEG-2, C-2, C-3, QA-REL-1, QA-PORT-1
- Sources: [[youtube-quota-costs]], [[youtube-api-error-reasons]]

## Context

Tests must not call YouTube. The quota is one shared bucket of 100 searches and 10,000
units a day for three people (C-2, C-3), CI runs on every push, and a suite that spends
quota would empty it before lunch and fail whenever Google is slow. But tests written
against invented JSON prove only that the code agrees with our imagination: the shapes
Google really returns are the thing worth testing against.

SEC-8 also requires that no fixture contains real user data, and LEG-2 requires every
stored copy of YouTube API data to be deleted or refreshed within 30 days — a committed
fixture is a stored copy.

## Decision

1. **Two providers behind one port.** `GoogleYouTubeProvider` talks to Google;
   `FixtureYouTubeProvider` answers from JSON. Tests use the fixture one, which also
   counts every call and every write and can be told to fail a chosen call, so a test can
   assert "0 API calls" or "exactly 3 attempts" rather than just an outcome (TQ-5).
2. **Two kinds of fixture.** Hand-written domain fixtures
   (`tests/fixtures/domain/basic.json`), small and entirely synthetic, for logic; and
   recorded cassettes (`tests/fixtures/cassettes/`), real responses for shape.
3. **Recording is budgeted.** `scripts/record_fixtures.py` refuses to start without
   `--budget-searches` and `--budget-units`, stops before a call that would exceed them,
   and uses the API key only — it never signs in, so no user data can be recorded.
4. **Scrubbing happens in memory; the raw response never reaches disk.**
   `scripts/scrub_fixtures.py` replaces channel IDs, playlist IDs, channel names, handles,
   custom URLs, e-mail addresses and URLs with synthetic values, using the same
   replacement everywhere so a fixture stays internally consistent, and is idempotent.
   `--check` fails CI if a committed fixture still holds an e-mail address.
5. **Video IDs, titles and descriptions of public videos are kept**, because a fixture
   whose text is nonsense cannot test tokenising, scoring or the untrusted-text rules.
6. **CI blocks the network outright**, with `pytest-socket` (`--disable-socket
   --allow-unix-socket`), so a test that reaches for the network fails rather than
   quietly costing quota. This is the backstop that makes rule 1 true rather than
   intended.

## Consequences

- Good: the whole suite runs offline, on any machine, in seconds, and costs nothing.
- Good: recorded shapes have already caught things our imagination missed — for example
  that `search.list` answers an empty query with 50 arbitrary videos rather than an error
  (see [[youtube-api-error-reasons]]).
- Good: a budgeted recorder means re-recording after an API change is a known, small cost
  rather than something nobody dares do.
- Cost: cassettes go stale silently. Nothing tells us Google changed a field; only a
  re-record does. The live-API workflow (#84) is the intended early warning.
- Cost: the scrubber is a list of shapes we thought of, not a proof. It is checked by
  hand before committing, as the work plan requires.
- **Open, and a team decision before `v1.0.0`:** LEG-2 gives stored API data 30 days.
  The cassettes recorded on 2026-11-29 are inside that window for the whole project, but
  the repository outlives it. Either scrub video IDs and titles as well, accepting less
  realistic fixtures, or delete the cassettes at the final tag and keep only the synthetic
  domain fixtures.

## Alternatives considered

- **A VCR-style HTTP library** (`vcrpy`, `responses`). More machinery, and it records at
  the HTTP layer, so secrets in URLs and headers have to be scrubbed too. Our provider
  already has one choke point for responses, which is a smaller surface.
- **Mocking `googleapiclient` directly in each test.** Every test would then encode our
  assumptions about Google's JSON, which is exactly what fixtures exist to avoid.
- **Hitting the live API in CI with a small budget.** Flaky, leaks the key into Actions,
  and shares a quota the team needs for development. Kept as a separate, manually
  triggered workflow instead.
- **Letting CI reach the network without blocking it.** The block is what turns "tests
  shouldn't call YouTube" into something the build enforces.
