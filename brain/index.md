# Brain Index

Entry point to the team's second brain (PARA structure).

## Areas
- [[srs-conventions]] - ID scheme, requirement record, wording rules for the SRS
- [[ai-session-srs-planning]] - AI session record: SRS planning and first research notes
- [[ai-session-repo-skeleton-and-ci]] - AI session record: repo skeleton, CI, config loader and Spike S1
- [[ai-session-platform-adapters]] - AI session record: storage, quota, YouTube adapter, sign-in, security tests and docs
- [[ai-session-mcp-layer-d0-d3]] - AI session record: MCP layer, contracts, local-check, validators and diagrams
- [[ai-session-d3-integration-and-server-layer]] - AI session record: integration fixes, reviews, envelope, input models, troubleshooting, walking skeleton
- [[ai-session-2026-11-27-domain-core]] - AI session, 25-30 Nov 2026: repo setup, PR reviews, domain core, services
- [[ai-session-d6-channels-recommend-engagement-ci]] - AI session, 30 Nov - 1 Dec 2026: channel scoring, recommender, engagement, PR queue, live-API and OS CI

## Projects
- [[adr-0005-notes]] - input for ADR-0005: elicitation when available, token + chat turn otherwise
- [[adr-0004-notes]] - input for ADR-0004: confirmation token, hashed, single-use, 10 minutes
- [[stage-2-review]] - Stage 2 (design): what worked, what did not, what to change
- [[stage-3-review]] - Stage 3 (testing): what worked, what did not, what to change

## Resources
- [[mcp-architecture-overview]] - MCP host/client/server model, stateless discovery, primitives (spec 2026-07-28)
- [[mcp-sdk-v2-notes]] - MCP Python SDK v2 (mcp==2.3.0) findings from Spike S2: results, errors, elicitation, stdio
- [[mcp-sdk-argument-validation]] - SDK argument checks bypass our INVALID_INPUT; middleware runs first; client tolerates stray stdout
- [[second-brain-pattern]] - PARA folders and the ingest/refine/query loop
- [[youtube-api-missing-endpoints]] - what the YouTube API cannot provide
- [[youtube-quota-costs]] - quota buckets and unit costs (June 2026 model)
- [[youtube-oauth-installed-app]] - OAuth flow and token lifetime for installed apps
- [[oauth-on-stdio-spike]] - Spike S1: stdout, timeout and logging behaviour of the sign-in flow
- [[youtube-api-error-reasons]] - Spikes S4 and S5: real error reasons, and what one FR-1 run really costs
- [[prompt-injection-and-confirmation]] - prompt injection risks and server-enforced confirmation
- [[iso-8601-durations]] - how YouTube reports video length and how to parse it
- [[tf-idf-cosine-similarity]] - TF-IDF weights and cosine similarity, with a worked example
- [[youtube-api-resources-and-fields]] - resources, fields, and errors our features rely on
- [[youtube-api-services-terms]] - YouTube API policies for storage, deletion, revocation, and credentials
