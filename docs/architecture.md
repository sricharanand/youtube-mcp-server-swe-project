# Design Document: YouTube Video Intelligence MCP Server

**Team Tapoutondis**

| Name | Roll number |
|---|---|
| Thrissha Arcot | BT2024024 |
| Thapan Komaravelly | BT2024076 |
| Sricharan Anand | BT2024100 |

**Document details**

| | |
|---|---|
| **Status** | Stage 2 design, updated 2026-12-07 |
| **Owner** | Thapan Komaravelly |
| **Requirements** | SE-2 (design docs and diagrams), C-6 and SE-6 (one provider interface), SRS 2.1, 3.3, 3.4 |
| **Decisions** | ADRs [0001](adr/0001-hexagonal-arch-yt-provider-interface.md), [0002](adr/0002-own-tfidf-implementation.md), [0003](adr/0003-playlist-selection-by-dp.md), [0004](adr/0004-confirmation-token.md), [0005](adr/0005-elicitation-when-available.md), [0006](adr/0006-credential-storage-and-sign-in.md), [0007](adr/0007-quota-ledger-and-preflight.md), [0008](adr/0008-fixtures-record-replay-and-socket-blocked-ci.md), [0009](adr/0009-preview-playlist-accept-optional-candidate-video-ids.md), [0010](adr/0010-skills-as-read-only-resources.md), [0011](adr/0011-derived-metric-labelling.md), [0012](adr/0012-channel-candidates-from-video-search.md) |
| **Brain notes** | [[mcp-architecture-overview]], [[mcp-sdk-v2-notes]], [[adr-0005-notes]], [[prompt-injection-and-confirmation]], [[youtube-quota-costs]] |

## 1. What the system is

The system is a local **MCP server** that an AI client (Claude Desktop, or VS Code with GitHub Copilot) starts on the user's computer. It gives the AI client 7 tools to discover, analyse and curate YouTube videos through the official YouTube Data API v3. Six tools only read data. One, `create_playlist`, writes to the user's account, and only after the user has approved a preview.

Four forces shape the design:

1. **One dangerous action.** The only write is creating a playlist. Text in video metadata is controlled by strangers and can try to talk the AI client into writing (indirect prompt injection, OWASP LLM01). The server, not the model, must decide whether a write is allowed (BR-3).
2. **A hard budget.** The project has 10,000 quota units and 100 `search.list` calls per day, shared by the whole team (C-2). Every request must be costed and checked before it spends anything (AUTH-7).
3. **Tests without the internet.** CI must never call the live API (TQ-5). So every YouTube call has to go through one interface that tests can swap for recorded fixtures (C-6, SE-6).
4. **Logic worth testing on its own.** Ranking, duration handling and playlist selection are the parts most likely to be wrong and most valuable to get right. They should be plain functions that can be tested without mocks.

### 1.1 Use cases

Source: [`diagrams/use-cases.mmd`](diagrams/use-cases.mmd).

```mermaid
flowchart LR
  learner(["Learner"])
  member(["Team member"])
  subgraph sys ["YouTube MCP Server"]
    uc1(["UC-1 Find similar videos"])
    uc2(["UC-2 Find similar channels"])
    uc3(["UC-3 Get recommendations"])
    uc4(["UC-4 Analyse engagement"])
    uc5(["UC-5 Build constrained playlist"])
    uc7(["UC-7 Run an agent skill"])
    uc6(["UC-6 Authorise and check quota"])
  end
  google["Google:<br/>YouTube Data API v3<br/>and OAuth sign-in"]
  learner --- uc1
  learner --- uc2
  learner --- uc3
  learner --- uc4
  learner --- uc5
  learner --- uc7
  member --- uc7
  uc3 -.->|include| uc6
  uc4 -.->|include| uc6
  uc5 -.->|include| uc6
  uc7 -.->|"include<br/>(video-to-playlist)"| uc5
  uc6 --- google
```

### 1.2 Diagrams in this document

| Diagram | Kind | Section |
|---|---|---|
| Use cases | UML use case | 1.1 |
| System context and containers | C4 levels 1 and 2 | 3 |
| Components | UML component | 4 |
| Domain model and ports | UML class | 4.2 |
| `find_similar_videos` | UML sequence | 5.1 |
| `create_playlist` write gate | UML activity | 5.2 |
| Confirmation token | UML state machine | 5.3 |
| Playlist solver | UML activity | 5.4 |
| Deployment | UML deployment | 6 |
| Stored data | Entity relationship | 7 |

## 2. Architectural style: ports and adapters (hexagonal)

The code is arranged in rings. The inner rings hold the product's logic and know nothing about MCP, Google or SQLite. The outer rings translate between that logic and the outside world.

| Ring | Folder | Owns | Knows about |
|---|---|---|---|
| **Domain** (centre) | `domain/` | Data models, ID parsing, durations, text cleaning, TF-IDF, video and channel scoring, recommender, engagement statistics, playlist solver, cost model | Only itself. No I/O at all. |
| **Ports** | `ports/` | Interfaces (Python `Protocol`s): `YouTubeProvider`, `QuotaLedger`, `MetadataCache`, `PreviewStore`, `CredentialStore`, `Clock` | Domain models |
| **Services** (use cases) | `services/` | One recipe per tool: check the quota estimate, fetch data through ports, call the domain, return a domain result | Domain and ports, never a concrete adapter |
| **Driving adapter** | `server/` | MCP side: tool registration, input validation, the result envelope, error results, the confirmation gate, skill resources | Services and domain models |
| **Driven adapters** | `adapters/` | Real implementations of the ports: Google and fixture YouTube providers, quota metering, retry, error mapping, OAuth, OS keyring, SQLite repositories | Ports and domain models |
| **Composition root** | `container.py` | Builds the adapters and hands them to the services; picks the Google or the fixture provider from configuration | Everything, and nothing depends on it |

**Dependency rule:** imports point inward only. `domain/` imports nothing else from the project; `services/` must not import `adapters/` or `server/`. CI enforces this with `import-linter` contracts in `pyproject.toml`, so a wrong import fails the build rather than slipping through review.

**Why this style.** C-6 and SE-6 require every YouTube call to go through one provider interface. With a `YouTubeProvider` port, the same service code runs against Google in production and against `FixtureYouTubeProvider` in every test, which is how CI makes zero live calls. The pure domain can be unit-tested with plain inputs and outputs, including property-based tests of the playlist solver.

**Alternative rejected.** Tool handlers that call `googleapiclient` directly would be quicker to start, but every test would need HTTP mocking, YouTube's JSON shapes would leak into the ranking code, and there would be no single place to meter quota or map errors. Details are in ADR-0001.

## 3. System context and containers (C4 levels 1 and 2)

Source: [`diagrams/c4-container.mmd`](diagrams/c4-container.mmd). The SRS context diagram is in [`diagrams/context.mmd`](diagrams/context.mmd).

```mermaid
flowchart LR
    user(["Learner<br/>(authorised user)"])

    subgraph laptop["User's computer"]
        client["AI client<br/>Claude Desktop / VS Code + Copilot"]
        server["ytintel MCP server<br/>Python 3.11+, stdio process"]
        db[("SQLite database<br/>metadata cache, quota ledger,<br/>pending previews")]
        keyring[("OS keyring<br/>OAuth tokens")]
        browser["Default web browser"]
    end

    subgraph google["Google services (HTTPS, TLS 1.2+)"]
        oauth["Google OAuth 2.0<br/>consent, token, revoke"]
        yt["YouTube Data API v3"]
    end

    user -- "asks in natural language" --> client
    client -- "MCP: JSON-RPC 2.0 over stdio" --> server
    server -- "reads and writes" --> db
    server -- "loads and saves tokens" --> keyring
    server -- "opens consent page" --> browser
    browser -- "user signs in" --> oauth
    browser -- "redirect to 127.0.0.1 (temporary port)" --> server
    server -- "token exchange, refresh, revoke" --> oauth
    server -- "reads (API key or OAuth),<br/>2 write methods only" --> yt
```

| Container | Technology | Responsibility | Requirements |
|---|---|---|---|
| AI client | Claude Desktop, VS Code + Copilot | Turns the user's request into tool calls, shows results, holds the confirmation turn in the chat | AS-5, SK-2.2 |
| ytintel MCP server | Python 3.11+, MCP Python SDK 2.x | Exposes exactly 7 tools and the skill resources; enforces validation, quota and confirmation | IF-SW-1, IF-COM-1 |
| SQLite database | Python `sqlite3`, WAL mode, one file outside the repo | Public metadata cache (24 h), quota ledger (30 days), pending previews (token hash only) | IF-SW-8, DATA-1…DATA-5 |
| OS keyring | `keyring` library | Stores OAuth tokens, never as plain text in the project | SEC-1 |
| Default browser | System browser | Shows Google's consent page; returns the code to a temporary loopback port | IF-UI-7, IF-COM-3 |
| Google OAuth 2.0 | Installed-app flow | Consent, token exchange and refresh, revocation at sign-out | AUTH-1…AUTH-4, LEG-4 |
| YouTube Data API v3 | REST over HTTPS | The only data source, and the only place writes go | C-1, IF-SW-6 |

What leaves the computer: only HTTPS requests to Google's sign-in, token and YouTube API hosts (IF-COM-2, IF-COM-4). The server opens no listening port except during sign-in.

## 4. Components (inside the server process)

Source: [`diagrams/component.mmd`](diagrams/component.mmd). Arrows mean "depends on"; every arrow points toward the core.

```mermaid
flowchart TB
    client["AI client"]

    subgraph driving["Driving side"]
        server["server/<br/>tool handlers, input models,<br/>result envelope, errors,<br/>confirmation gate, skill resources"]
    end

    services["services/<br/>one use case per tool:<br/>preflight, fetch via ports,<br/>call domain, return result"]

    subgraph core["Core (no I/O)"]
        domain["domain/<br/>models, ids, durations, text,<br/>TF-IDF, scoring, recommender,<br/>engagement, playlist solver,<br/>cost model"]
        ports["ports/<br/>YouTubeProvider, QuotaLedger,<br/>MetadataCache, PreviewStore,<br/>CredentialStore, Clock"]
    end

    subgraph driven["Driven side"]
        adapters["adapters/<br/>Google + Fixture providers,<br/>metering, retry, error map,<br/>OAuth, keyring, SQLite repos"]
    end

    container["container.py<br/>composition root"]

    ext_yt["YouTube Data API v3"]
    ext_oauth["Google OAuth 2.0"]
    ext_db[("SQLite")]
    ext_kr[("OS keyring")]

    client -- "tools/call over stdio" --> server
    server --> services
    server --> domain
    services --> domain
    services --> ports
    adapters -. "implements" .-> ports
    adapters --> domain
    container -. "wires adapters into services" .-> services
    container -.-> adapters
    container -.-> server
    adapters --> ext_yt
    adapters --> ext_oauth
    adapters --> ext_db
    adapters --> ext_kr
```

How one tool call moves through the rings, using `find_similar_videos` as the example:

1. **server/** receives `tools/call`, validates the input model (a bad ID or `limit = 51` is rejected with `INVALID_INPUT` and 0 API calls, SEC-2), and calls the service.
2. **services/** asks the cost model for an estimate (at most 3 searches and about 5 units) and has the preflight check and reserve it against the ledger. If there isn't enough quota, it fails with `QUOTA_INSUFFICIENT` before any API call (AUTH-7).
3. The service fetches the seed and candidates **through the `YouTubeProvider` port**. The adapter behind it checks the cache first, retries reads on 5xx errors, records every call's cost in the ledger, and maps Google's error reasons to our error codes.
4. The service passes plain domain objects to **domain/**, which filters, scores and ranks them deterministically.
5. **server/** wraps the result in the envelope: a summary of up to 3 sentences built only from numbers and our own words, plus structured content with every YouTube string inside an `untrusted` object (IF-UI-1, SEC-5).

The other tools follow the same path. Only `create_playlist` adds the gate described in section 5.2.

### 4.1 Responsibilities per component

| Component | Key files | Requirements it carries |
|---|---|---|
| Tool handlers | `server/tools.py`, `server/app.py` | IF-SW-1 (exactly 7 tools), IF-SW-3 (stable order), IF-UI-8 (descriptions) |
| Input and output models | `server/inputs.py`, `server/outputs.py`, `schemas/` | SEC-2, IF-SW-2 (JSON Schema 2020-12) |
| Result envelope | `server/envelope.py` | IF-UI-1, IF-UI-2, IF-UI-3, SEC-5 |
| Errors and messages | `server/errors.py`, `server/messages.py` | IF-SW-5, IF-UI-6, QA-USE-1 (10 codes) |
| Confirmation gate | `server/confirmation.py`, `services/playlist_create.py` | FR-5.3, IF-UI-5, SEC-4, SAFE-3, BR-3, BR-4 |
| Skill resources | `server/skills.py` | SK-6.4 |
| Preflight and cost model | `services/preflight.py`, `domain/cost_model.py` | AUTH-7, FR-5.8, BR-6, TQ-6 |
| YouTube provider | `adapters/youtube/` | IF-SW-6, AUTH-5, AUTH-8, QA-REL-1, SAFE-1 |
| OAuth and credentials | `adapters/auth/` | AUTH-1…AUTH-4, IF-COM-3, SEC-1, LEG-4 |
| Storage | `adapters/storage/` | IF-SW-7, IF-SW-8, DATA-1…DATA-6, LEG-2 |
| Logging | `observability/logging.py` | IF-COM-1 (stderr only), QA-OBS-1, SEC-6 |

### 4.2 Domain model and ports (the frozen contract)

Source: [`diagrams/class.mmd`](diagrams/class.mmd). This is the contract every ring codes against (`domain/models.py` and `ports/`, task #13). YouTube text is always `Untrusted` (SEC-5), and `YouTubeProvider` has exactly two write methods and no update or delete (SAFE-1, BR-5). It matches the contract as merged in #105, and every port method is shown. Supporting value types (IDs, activity items, engagement counts, `OAuthGrant`) are left out to keep the diagram readable. A quota reservation is always released, on success and on every error path, so unused quota is never held (AUTH-7).

```mermaid
classDiagram
    direction TB

    class Untrusted {
        +text: str
    }
    class Video {
        +id: VideoId
        +title: Untrusted
        +description: Untrusted
        +tags: tuple~Untrusted~
        +channel_id: ChannelId
        +channel_title: Untrusted
        +category_id: CategoryId
        +duration_seconds: int
        +published_at: datetime
        +language: str | None
        +is_public: bool
        +age_restricted: bool
        +live_status: LiveStatus
    }
    class Channel {
        +id: ChannelId
        +title: Untrusted
        +description: Untrusted
        +keywords: tuple~Untrusted~
        +subscriber_count: int | None
        +video_count: int
        +uploads_playlist_id: PlaylistId
    }
    class RankedVideo {
        +video: Video
        +score: float
        +features: VideoFeatureScores
    }
    class VideoFeatureScores {
        +text: float
        +category: float
        +duration: float
        +channel_overlap: float
    }
    class RankedChannel {
        +channel: Channel
        +score: float
        +features: ChannelFeatureScores
    }
    class ChannelFeatureScores {
        +text: float
        +category_mix: float
        +subscriber_band: float
    }
    class Recommendation {
        +video: Video
        +score: float
        +reason: str
        +matched_terms: tuple~Untrusted~
    }
    class EngagementReport {
        +current: EngagementMetrics
        +comparison: EngagementMetrics | None
    }
    class EngagementMetrics {
        +period: Period
        +top_channels: tuple~ChannelCount~
        +top_categories: tuple~CategoryCount~
        +monthly_trend: tuple~MonthCount~
        +duration_histogram: dict
        +excluded_videos: int
    }
    class PlaylistConstraints {
        +topic: str
        +total_minutes: int
        +max_video_minutes: int
        +language: str
        +candidate_video_ids: tuple~VideoId~ | None
    }
    class Proposal {
        +videos: tuple~Video~
        +total_seconds: int
        +target_seconds: int
        +within_tolerance: bool
        +shortfall_seconds: int
        +excluded_count: int
    }
    class PendingPreview {
        +token_hash: str
        +video_ids: tuple~VideoId~
        +default_title: str
        +created_at: datetime
        +expires_at: datetime
        +status: TokenStatus
    }
    class TokenStatus {
        <<enumeration>>
        ISSUED
        USED
        REPLACED
        EXPIRED
    }
    class CostEstimate {
        +searches: int
        +units: int
    }
    class QuotaUsage {
        +searches_used: int
        +searches_limit: int
        +units_used: int
        +units_limit: int
        +resets_at: datetime
        +searches_remaining() int
        +units_remaining() int
    }

    class YouTubeProvider {
        <<interface>>
        +search_videos(query, max_results, channel_id, language) list~VideoId~
        +search_channels(query, max_results) list~ChannelId~
        +get_videos(ids, cacheable) list~Video~
        +get_channels(ids, cacheable) list~Channel~
        +resolve_handle(handle) ChannelId | None
        +resolve_username(username) ChannelId | None
        +get_categories(region_code) list~VideoCategory~
        +my_channel_id() ChannelId | None
        +liked_videos() list~ActivityItem~
        +my_playlists() list~PlaylistId~
        +playlist_items(playlist_id) list~ActivityItem~
        +subscriptions() list~Subscription~
        +insert_playlist(title, description) PlaylistId
        +insert_playlist_item(playlist_id, video_id, position) None
    }
    class QuotaLedger {
        <<interface>>
        +usage(now) QuotaUsage
        +try_reserve(estimate, tool, now) ReservationId | None
        +record(entry, reservation) None
        +release(reservation) None
        +purge(now) int
    }
    class PreviewStore {
        <<interface>>
        +save(preview) None
        +get(token_hash) PendingPreview | None
        +consume(token_hash, now) bool
        +purge(now) int
    }
    class MetadataCache {
        <<interface>>
        +get_videos(ids, now) dict
        +put_videos(videos, now) None
        +get_channels(ids, now) dict
        +put_channels(channels, now) None
        +get_categories(region_code, now) list~VideoCategory~ | None
        +put_categories(region_code, categories, now) None
        +purge(now) int
    }
    class CredentialStore {
        <<interface>>
        +load() OAuthGrant | None
        +save(grant) None
        +delete() None
    }
    class Clock {
        <<interface>>
        +now() datetime
    }

    Video *-- Untrusted
    Channel *-- Untrusted
    RankedVideo o-- Video
    RankedVideo *-- VideoFeatureScores
    RankedChannel o-- Channel
    RankedChannel *-- ChannelFeatureScores
    Recommendation o-- Video
    EngagementReport *-- EngagementMetrics
    Proposal o-- Video
    PendingPreview --> TokenStatus
    YouTubeProvider ..> Video : returns
    YouTubeProvider ..> Channel : returns
    QuotaLedger ..> CostEstimate : checks
    QuotaLedger ..> QuotaUsage : returns
    PreviewStore ..> PendingPreview : stores
```

## 5. Key runtime flows

### 5.1 Read tools

All six read tools follow the five steps in section 4. Tools that read the user's own data (`recommend_videos`, `analyse_engagement`) also need a read-only OAuth token. With no token, or an expired one, they return `AUTH_REQUIRED` and make 0 data calls (AUTH-4). That data is kept in memory for the one call and is never cached or logged (DATA-3).

The sequence below shows `find_similar_videos` (FR-1) step by step, including the three ways it stops early with 0 or few API calls. Once quota is reserved, the service releases the reservation in a `finally`, so the early `RESOURCE_UNAVAILABLE` exit frees it too. Source: [`diagrams/fr1-sequence.mmd`](diagrams/fr1-sequence.mmd).

```mermaid
sequenceDiagram
    autonumber
    participant C as AI client
    participant S as server/
    participant V as services/
    participant Q as QuotaLedger
    participant P as YouTubeProvider
    participant D as domain/

    C->>S: tools/call find_similar_videos(video, limit)
    S->>S: validate input (FR-1.1, SEC-2)
    alt malformed reference or limit outside 1 to 50
        S-->>C: INVALID_INPUT, 0 API calls (FR-1.6)
    end
    S->>V: similar_videos(video_id, limit)
    V->>D: estimate cost (worst case: 3 searches, 5 units)
    V->>Q: try_reserve(estimate, tool, now)
    alt not enough quota left
        Q-->>V: None
        V-->>S: QUOTA_INSUFFICIENT
        S-->>C: error with reset time, 0 API calls (AUTH-7)
    end
    Q-->>V: reservation
    Note over V,Q: from here on, every path ends with release(reservation),<br/>in a finally, errors included
    V->>P: get_videos([seed])
    Note over P: adapter checks the 24 h cache first,<br/>records every call: record(entry, reservation)
    alt seed private or deleted
        P-->>V: []
        V->>Q: release(reservation)
        V-->>S: RESOURCE_UNAVAILABLE
        S-->>C: error, try a different video (FR-1.6)
    end
    V->>D: build up to 3 queries from title keywords, tags, channel
    loop at most 3 times (FR-1.2)
        V->>P: search_videos(query)
    end
    V->>P: get_videos(candidate ids)
    V->>D: exclude seed, private, deleted, age-restricted (FR-1.5)
    V->>D: score and rank: 4 features, 0.25 each (FR-1.3)
    D-->>V: top N RankedVideo
    V->>Q: release(reservation)
    Note over Q: frees whatever the calls didn't use
    V-->>S: ranked results
    S->>S: build envelope: summary from numbers only,<br/>YouTube text under untrusted (IF-UI-1, SEC-5)
    S-->>C: result with overall and 4 feature scores (FR-1.4)
```

### 5.2 Write flow: `create_playlist`

Source: [`diagrams/create-playlist-gate.mmd`](diagrams/create-playlist-gate.mmd). The SRS sequence diagram is in [`diagrams/uc5-sequence.mmd`](diagrams/uc5-sequence.mmd).

`create_playlist` is the only code path that changes a user's YouTube account. It takes **only** a confirmation token and an optional title, never a list of videos (IF-SW-4). The videos come from the preview the token is bound to, so text in video metadata cannot change what gets created.

```mermaid
flowchart TD
    start(["create_playlist(token, title?)"]) --> s1{"1. Input shape valid?"}
    s1 -- no --> e1["INVALID_INPUT<br/>0 API calls"]
    s1 -- yes --> s2{"2. Token hash found,<br/>issued, not used,<br/>not replaced, under 10 min?"}
    s2 -- no --> e2["CONFIRMATION_INVALID<br/>0 writes"]
    s2 -- yes --> s3{"3. Client supports<br/>form elicitation?"}
    s3 -- yes --> ask{"User accepts<br/>count, total, title?"}
    ask -- no --> e3["CONFIRMATION_INVALID<br/>nothing created, 0 writes"]
    ask -- yes --> s4
    s3 -- no --> s4{"4. Write scope granted?"}
    s4 -- no --> consent["One incremental consent<br/>readonly + force-ssl"]
    consent --> s4b{"Granted now?"}
    s4b -- no --> e4["INSUFFICIENT_SCOPE<br/>0 writes"]
    s4b -- yes --> s5
    s4 -- yes --> s5{"5. Quota left for<br/>1 + 50 + 50 x n units?"}
    s5 -- no --> e5["QUOTA_INSUFFICIENT<br/>0 API calls"]
    s5 -- yes --> s6{"6. Account has a<br/>YouTube channel?"}
    s6 -- no --> e6["NO_CHANNEL<br/>token stays valid"]
    s6 -- yes --> s7{"7. Atomic consume:<br/>exactly 1 row updated?"}
    s7 -- no --> e7["CONFIRMATION_INVALID<br/>lost a race, 0 writes"]
    s7 -- yes --> w1["8a. playlists.insert<br/>privacy = private"]
    w1 --> w2["8b. playlistItems.insert<br/>in preview order"]
    w2 --> more{"Item failed?"}
    more -- "yes: stop, no retry, no delete" --> done
    more -- "no, more items" --> w2
    more -- "no, all added" --> done(["9. Return link,<br/>k of n added, failed IDs"])
```

The steps run in this order, and **every check runs before the first write**:

| Step | What happens | Why here | Fails with |
|---|---|---|---|
| 1. Validate input | Token is a string; title, if given, is short plain text | Cheapest check first; bad input costs nothing | `INVALID_INPUT` |
| 2. Check the token | Look up the SHA-256 hash of the token. It must be issued, not used, not replaced by a newer preview, and under 10 minutes old | Proves the request matches a preview the user was shown (SEC-4, BR-4). Only the hash is stored, so a copy of the database can't be used to create a playlist (DATA-4) | `CONFIRMATION_INVALID` |
| 3. Ask the user (if possible) | If the client supports MCP form elicitation, the server asks the user directly to accept or decline: number of videos, total duration, title | The token proves *what* will be created, but not that the *user* approved it. A misled model could call the tool on its own; elicitation puts the approval in the user's hands (IF-UI-5). Clients without form elicitation rely on the token plus the skill's confirmation turn (SK-2.2, TBD-9) | Declined, closed or malformed answer: `CONFIRMATION_INVALID`, nothing created |
| 4. Check write permission | The stored grant must include `youtube.force-ssl`. If not, one incremental consent asks for read and write together | Least privilege: users who only explore never grant write access (AUTH-2, BR-2). The granted scopes are checked, not assumed (AUTH-3) | `INSUFFICIENT_SCOPE` |
| 5. Check quota | Estimate `1 + 50 + 50 × n` units (channel check, playlist insert, one insert per video) against what's left today | A playlist that runs out of quota halfway is half-built and can't be cleaned up (FR-5.8, AUTH-7) | `QUOTA_INSUFFICIENT` |
| 6. Check for a channel | The account must have a YouTube channel | Google refuses playlists for accounts without one (C-5, FR-5.7). The token stays valid so the user can create a channel and retry | `NO_CHANNEL` |
| 7. Consume the token | One database update marks the token used, and only succeeds if it was still unused | Done **after** the checks above so a refusal doesn't burn the token. Done **atomically** so two simultaneous calls with one token create exactly one playlist (DATA-4 AC-2) | `CONFIRMATION_INVALID` |
| 8. Write | Create the playlist with privacy **private**, then add each video in preview order. On the first failure, stop: no retry, no delete | Private limits the damage of a wrong proposal (SAFE-2). Retrying could add duplicates; deleting is forbidden (SAFE-1, SAFE-4, BR-5) | Partial result reported |
| 9. Report | Playlist link, "k of n added", and any video that failed | The user sees exactly what happened (FR-5.5) | Nothing |

**Defence in depth against prompt injection.** No single layer is trusted on its own:

1. YouTube text only ever appears inside `untrusted` fields, never in summaries or tool descriptions (SEC-5).
2. `create_playlist` accepts a server-made token, not a video list (IF-SW-4).
3. The token is random, hashed, single-use and short-lived (SEC-4).
4. The user approves directly through form elicitation where the client supports it (IF-UI-5).
5. The `video-to-playlist` skill never calls `create_playlist` in the same turn as the preview (SK-2.2).
6. Even if everything else failed, the playlist is private and nothing existing is ever changed or deleted (SAFE-1, SAFE-2).

### 5.3 Confirmation token states

A token is accepted only while **Issued**. It becomes **Used** after step 7, **Replaced** when the same user asks for a new preview, or **Expired** after 10 minutes. All three are rejected, and every token row is deleted 24 hours after it leaves Issued (DATA-4). Source: [`diagrams/token-state.mmd`](diagrams/token-state.mmd) (SRS Figure B.4).

```mermaid
stateDiagram-v2
  [*] --> Issued : preview_playlist returns token
  Issued --> Used : create_playlist accepts it (one transaction, DATA-4)
  Issued --> Replaced : a new preview is requested
  Issued --> Expired : 10 minutes pass (SEC-4)
  Used --> Deleted : 24 h later
  Replaced --> Deleted : 24 h later
  Expired --> Deleted : 24 h later
  Deleted --> [*]
  note right of Used : Any later use is rejected with CONFIRMATION_INVALID
```

### 5.4 Playlist solver (`preview_playlist`)

Source: [`diagrams/solver-activity.mmd`](diagrams/solver-activity.mmd). The solver filters the pool, uses an exact dynamic-programming search (ADR-0003) to find the most relevant set within 5% of the requested total, and otherwise returns the closest set with its signed `shortfall_seconds` (FR-5.2, FR-5.6, FR-5.9). With `candidate_video_ids` it skips searching entirely (ADR-0009).

```mermaid
flowchart TD
    start(["preview_playlist(topic, total_minutes,<br/>max_video_minutes, language,<br/>candidate_video_ids?)"]) --> ids{"candidate_video_ids<br/>given?"}
    ids -- "yes (ADR-0009)" --> fetch1["videos.list for the IDs<br/>0 searches, 1 unit"]
    ids -- no --> search["Build the pool from the topic<br/>at most 3 search.list calls (FR-5.10)"]
    search --> fetch2["videos.list for the pool"]
    fetch1 --> filter
    fetch2 --> filter["Filter: drop private, deleted,<br/>age-restricted, live or upcoming (FR-1.5);<br/>drop longer than max_video_minutes<br/>or not in the language (FR-5.9)"]
    filter --> any{"Any video left?"}
    any -- no --> none(["'0 videos qualified'<br/>no proposal, no token"])
    any -- yes --> rank["Rank the pool by relevance to the topic<br/>(TF-IDF cosine similarity)"]
    rank --> solve["Exact DP (ADR-0003): the most relevant<br/>set whose total is within 5%<br/>of total_minutes (FR-5.2)"]
    solve --> found{"Set within 5%<br/>exists?"}
    found -- yes --> ok["Proposal: within_tolerance = true,<br/>shortfall_seconds = 0"]
    found -- no --> closest["Exact DP (ADR-0003): the set whose<br/>total is closest to the target (FR-5.6)"]
    closest --> short["Proposal: within_tolerance = false,<br/>shortfall_seconds = target - total<br/>(negative when over the target)"]
    ok --> token
    short --> token["Issue the confirmation token,<br/>store its hash and the video order<br/>(replaces any older preview, BR-4)"]
    token --> done(["Preview rows, total, shortfall,<br/>'Nothing has been created yet.'"])
```

## 6. Deployment

Source: [`diagrams/deployment.mmd`](diagrams/deployment.mmd).

```mermaid
flowchart LR
    subgraph laptop["User's computer: Windows, macOS or Linux"]
        client["AI client process<br/>Claude Desktop or VS Code"]
        subgraph serverproc["Child process started by the client"]
            server["python -m ytintel<br/>stdin: requests, stdout: JSON-RPC only,<br/>stderr: JSON logs"]
            port["Loopback listener 127.0.0.1:random<br/>open only during sign-in,<br/>closes after 1 reply or 5 min"]
        end
        subgraph storage["Local storage (never in the repo)"]
            cfg["Config folder<br/>config.toml, API key,<br/>client_secret.json"]
            data[("Data folder<br/>ytintel.db, SQLite WAL")]
            keyring[("OS keyring<br/>OAuth tokens")]
        end
        browser["Default browser"]
    end

    subgraph cloud["Google (internet, HTTPS)"]
        accounts["accounts.google.com<br/>oauth2.googleapis.com"]
        api["www.googleapis.com/youtube/v3"]
    end

    client -- "spawns, then talks over stdio" --> server
    server -- "reads settings" --> cfg
    server -- "cache, ledger, previews" --> data
    server -- "load / save tokens" --> keyring
    server -- "opens consent URL" --> browser
    browser -- "user signs in" --> accounts
    browser -- "redirect: auth code + state" --> port
    port -- "hands code to" --> server
    server -- "token exchange, refresh, revoke" --> accounts
    server -- "API calls" --> api
```

- **No server to host.** The AI client starts `python -m ytintel` as a child process and talks to it over stdin and stdout. When the client quits, the server stops.
- **stdout is reserved for MCP.** Any other text on stdout would corrupt the JSON-RPC stream, so all logs go to stderr as JSON lines (IF-COM-1).
- **Sign-in is the only time a port opens.** The OAuth redirect listens on `127.0.0.1` on a random port, checks the `state` value, and closes after the first reply or 5 minutes (IF-COM-3). If no browser can be opened, the error message carries the sign-in link instead (IF-UI-7).
- **Nothing sensitive lives in the repository.** The API key and OAuth client secret are read from the user's config folder or environment variables (SEC-7). The database lives in the user's data folder (IF-SW-8). Tokens live in the OS keyring (SEC-1).
- **Supported platforms:** Windows, macOS and Linux after one documented setup command (QA-PORT-1).
- **Sign-out** (`ytintel auth logout`) revokes the token with Google, then deletes the tokens and the database file (DATA-6, LEG-3, LEG-4).

## 7. Data

One SQLite file, holding only the entities of SRS Table 6.1-A (DATA-1). User activity is in the diagram because the tools use it, but it is never written to disk (DATA-3). Source: [`diagrams/er.mmd`](diagrams/er.mmd).

```mermaid
erDiagram
  CHANNEL ||--o{ VIDEO : publishes
  CATEGORY ||--o{ VIDEO : classifies
  PENDING_PREVIEW }o--|{ VIDEO : "lists in order"
  USER_ACTIVITY_ITEM }o--|| VIDEO : "refers to (memory only)"
  CHANNEL {
    string channel_id PK
    string title "untrusted"
    string description "untrusted"
    string keywords "untrusted"
    int subscriber_count
    string uploads_playlist_id
    datetime fetched_at
  }
  VIDEO {
    string video_id PK
    string channel_id FK
    string category_id FK
    string title "untrusted"
    string description "untrusted"
    string tags "untrusted"
    string default_audio_language
    string duration "ISO 8601"
    bool age_restricted
    string privacy_status
    datetime fetched_at
  }
  CATEGORY {
    string category_id PK
    string name
    string region
  }
  PENDING_PREVIEW {
    string token_hash PK "SHA-256"
    string video_ids "ordered list"
    string default_title
    int total_seconds
    datetime created_at
    datetime expires_at
    datetime used_at
    bool replaced
  }
  USER_ACTIVITY_ITEM {
    string kind
    string item_id
    datetime date "TBD-7"
  }
  QUOTA_LEDGER_ENTRY {
    datetime timestamp PK
    string tool
    string method
    string bucket "search or units"
    int cost
    string outcome
  }
```

| Table | Contents | Kept for |
|---|---|---|
| `video_cache`, `channel_cache`, `category_cache` | Public metadata fetched by ID | Served for up to 24 h, then deleted (DATA-1, DATA-2); LEG-2's 30 days is only an upper limit |
| `pending_preview` | Token **hash**, ordered video IDs, default title, timestamps, used/replaced flags | Until 24 h after expiry or use (DATA-4) |
| `quota_ledger` | One row per API call: time, tool, method, bucket, cost, outcome. No personal data | 30 days (DATA-5) |

**Never stored:** the user's liked videos, subscriptions and playlists (memory only, DATA-3), raw confirmation tokens, OAuth tokens (keyring instead), and email addresses.

## 8. Cross-cutting concerns

| Concern | Decision | Requirements |
|---|---|---|
| Quota metering | A wrapper around every provider method records the cost of each call, successful or not, in the ledger. Costs come from one table in the cost model. Counts reset at midnight Pacific Time. | IF-SW-7, AUTH-6 |
| Pre-flight | Each workflow's cost is estimated and reserved in one transaction before any call; an estimate over budget is refused. | AUTH-7, BR-6 |
| Caching | The provider wrapper checks the cache before fetching public videos, channels and categories. User-data calls bypass the cache. | DATA-2, DATA-3 |
| Retry | Reads only, on 5xx errors: 3 attempts in total with growing waits. Writes are never retried. | QA-REL-1, SAFE-4 |
| Error mapping | Google errors are mapped by their `reason` field, not the HTTP status, to one of 10 codes. Anything unexpected becomes `INTERNAL_ERROR`. | AUTH-8, IF-SW-5 |
| Untrusted text | All YouTube strings are typed as untrusted in the domain and placed under `untrusted` in outputs. | SEC-5 |
| Secrets in output | A logging filter removes anything that looks like a token, key or email. Errors never include stack traces or tokens. | SEC-6, IF-UI-6 |
| Time | All stored timestamps are UTC; a `Clock` port is injected so expiry, cache age and the quota reset are testable. | SEC-4, DATA-2 |

## 9. Requirements to design map

| Concern | Where it is handled |
|---|---|
| Official API only (C-1, LEG-5) | Only `adapters/youtube/` talks to YouTube, and only through the methods in SRS Table 3.3-B |
| One provider interface (C-6, SE-6) | `ports/YouTubeProvider`, with Google and fixture implementations |
| Confirmation before write (FR-5.3, BR-3) | Section 5.2 gate in `services/playlist_create.py` and `server/confirmation.py` |
| No delete or modify (SAFE-1, BR-5) | The provider port has exactly two write methods; none update or delete |
| Quota (C-2, AUTH-6/7/8) | Cost model, preflight, metering wrapper, ledger |
| Testability without the network (TQ-5) | Fixture provider chosen in `container.py`; sockets blocked in CI |
| stdio protocol purity (IF-COM-1) | Logs to stderr only; a system test checks every stdout line is JSON-RPC |

## 10. Open points

- **Elicitation in the MCP SDK 2.x** (step 3) is decided in [ADR-0005](adr/0005-elicitation-when-available.md): the 2026-07-28 multi round-trip pattern plus the legacy push model (TBD-11). It was implemented in #165.
- **Channel-overlap feature** for FR-1.3 is defined in SRS v1.1 (`00_README` lists the gap).
- **TBD-7** (liked-video dates) and **TBD-12** (Google's 5xx and rate-limit reasons) affect engagement trends and retry rules. They're closed by the spikes in the plan.
