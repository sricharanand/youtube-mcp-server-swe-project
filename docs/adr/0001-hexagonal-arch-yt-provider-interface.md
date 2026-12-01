# ADR-0001: Ports and adapters (hexagonal) architecture, one YouTube provider interface

- Status: Accepted
- Date: 2026-11-27
- Deciders: Thapan K, Sricharan Anand, Thrissha Arcot
- Requirements: C-6, SE-6, SE-3, TQ-5, C-1, SAFE-1, BR-5, IF-SW-7, AUTH-7
- Sources: [[mcp-architecture-overview]], [[mcp-sdk-v2-notes]], [[youtube-quota-costs]]

## Context
The server is a local MCP server: the AI client starts it over stdio and calls
its 7 tools. Each tool does the same kind of work: check the quota, fetch data
from the YouTube Data API, run some logic (ranking, durations, the playlist
solver), and package the answer for the client. Four forces shape how the code
should be arranged:

1. CI must never call the live API (TQ-5), and every YouTube call must go
   through one provider interface so tests can swap in recorded fixtures
   (C-6, SE-6).
2. The team has 10,000 quota units and 100 searches a day (C-2). Every call
   has to be costed and recorded in one place (IF-SW-7, AUTH-7).
3. The only write is creating a playlist. Nothing in the code should be able to
   update or delete anything on YouTube (SAFE-1, BR-5).
4. Ranking, duration handling and the playlist solver are the parts most likely
   to be wrong. They should be testable with plain inputs and outputs, without
   mocking HTTP or MCP.

Three people build the code in parallel over 8 days, so the boundaries between
their parts must be fixed early and enforced by tooling, not by memory.

## Decision
We use ports and adapters (hexagonal architecture), in six parts under
src/ytintel/:

1. domain/: data models and pure logic (IDs, durations, text, TF-IDF, scoring,
   recommender, engagement, playlist solver, cost model, error codes). No I/O
   and no imports from the rest of the project.
2. ports/: Python Protocols the services depend on: YouTubeProvider,
   QuotaLedger, MetadataCache, PreviewStore, CredentialStore, Clock.
3. services/: one use case per tool. Each one estimates and reserves quota,
   fetches through ports, calls the domain and returns a domain result.
   Services never import adapters/ or server/.
4. server/: the MCP side (driving adapter). It registers tools, validates
   inputs, builds result envelopes and error results, runs the confirmation
   gate and exposes skill resources.
5. adapters/: real implementations of the ports (driven adapters): the Google
   and fixture YouTube providers, quota metering, retry, error mapping, OAuth,
   the OS keyring and SQLite repositories.
6. container.py: the composition root. It builds the adapters, picks the
   Google or the fixture provider from configuration, and hands them to the
   services. Nothing imports it except the entry point.

Two supporting modules sit beside the six parts: config.py loads settings from
the config file and environment (SEC-7), and observability/ is for logging to
stderr and redaction.

Every YouTube call goes through the YouTubeProvider port. The port has exactly
two write methods, insert_playlist and insert_playlist_item, and no update or
delete method.

Imports point inward only. CI enforces the two most important cases with
import-linter contracts in pyproject.toml, so breaking them fails the build:
domain/ imports nothing else from the project, and services/ never imports
adapters/ or server/. The other boundaries are checked in review.

## Consequences
- Good: the same service code runs against Google in production and against
  FixtureYouTubeProvider in every test, so CI makes 0 live calls (TQ-5, C-6).
- Good: quota metering, caching, retry and error mapping sit in one wrapper
  around the provider, so no tool can skip them (IF-SW-7, AUTH-8).
- Good: no code path can delete or modify YouTube data, because the port has
  no method for it (SAFE-1, BR-5).
- Good: domain logic gets plain unit and property-based tests, with no mocks.
- Good: the ports and domain models are the contract between the three of us
  (contract freeze, #36). After the freeze, each person works in their own
  ring.
- Cost: more files and some mapping code between Google's JSON and our domain
  models. A small change can touch the port, the adapter and the fixture.
- Cost: changing a port after the freeze breaks other people's code, so port
  changes need a PR reviewed by everyone who implements or uses that port.
- Risk: services could grow into a second place for logic. Rule: if it has no
  I/O, it belongs in domain/.

## Alternatives considered
- Tool handlers call googleapiclient directly: quickest to start, but every test
  needs HTTP mocking, YouTube's JSON shapes leak into the ranking code, and
  there is no single place to meter quota, cache or map errors. Rejected: it
  breaks C-6 and makes TQ-5 hard to meet.
- Layered (server -> services -> repositories) without ports: simpler, but
  services would depend on concrete Google and SQLite classes, so tests would
  still need patching. Rejected for the same testability reason.
