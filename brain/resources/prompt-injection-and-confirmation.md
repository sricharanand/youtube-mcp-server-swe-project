---
title: Prompt injection and server-enforced confirmation
type: resource-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-09
source: https://genai.owasp.org/llmrisk/llm01-prompt-injection/
requirements: [FR-5.3, IF-SW-4, IF-UI-5, BR-3, BR-4]
---

# Prompt injection and server-enforced confirmation

## Summary
Prompt injection is ranked LLM01:2025, first in the OWASP Top 10 for LLM Applications. It occurs when user prompts alter model behaviour or output in unintended ways, including through external websites or files. OWASP recommends constraining model behaviour, least-privilege access, human approval for high-risk actions, and separating external content from instructions. MCP elicitation lets a server request user input or approval during a tool call through the client.

## Key points
- Prompt injection is ranked LLM01:2025, first in the OWASP Top 10 for LLM Applications (2025 edition). ([OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/))
- OWASP describes prompt injection as user prompts altering model behaviour or output in unintended ways. ([OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/))
- Indirect prompt injection occurs when the model accepts input from external sources such as websites or files. ([OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/))
- OWASP's mitigations include constraining model behaviour, least-privilege access, requiring human approval for high-risk actions, and separating external content from instructions. ([OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/))
- The MCP revision dated 2025-06-18 added elicitation: a server can ask the user for input or approval during a tool call through the client. ([Cisco DevNet](https://blogs.cisco.com/developer/whats-new-in-mcp-elicitation-structured-content-and-oauth-enhancements))

## How this applies to our project
- Video titles, descriptions, and tags are external content that an attacker controls, so they are an indirect-injection channel (FR-5.3 AC-3).
- Creation must need a server-created confirmation token tied to the exact preview (IF-SW-4, BR-3, BR-4).
- The user's approval should come from an elicitation request shown by the client, not from the model (IF-UI-5).
- Metadata returned to the client should be marked as untrusted data.

## Links
- Related notes: [[srs-conventions]], [[youtube-oauth-installed-app]], [[mcp-architecture-overview]]
- Issues / PRs: #15
