"""preview_playlist: propose a playlist for a topic and a time budget (FR-5.1, FR-5.2, FR-5.6).

Makes no write call. Order of work, every step before the next:

1. Validate the input (SEC-2). A bad input costs 0 API calls.
2. Reserve the worst-case quota (AUTH-7): (3 searches, 4 units), or with candidate IDs
   (ADR-0009) 0 searches and ceil(n / 50) units.
3. Find candidate IDs: the caller's list, or up to 3 searches for the topic.
4. One videos.list pass for the candidates; unknown IDs are counted as excluded.
5. Relevance = TF-IDF cosine of each video to the topic, then the exact solver.
6. If there is a proposal, issue a confirmation token and store only its SHA-256 (SEC-6, DATA-4).
"""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import (
    PendingPreview,
    PlaylistConstraints,
    Proposal,
    TokenStatus,
    VideoId,
)
from ytintel.domain.playlist_solver import Candidate, solve
from ytintel.domain.text import tokenize
from ytintel.domain.tfidf import build_idf, cosine, vectorize
from ytintel.domain.video_scoring import document_tokens
from ytintel.ports.clock import Clock
from ytintel.ports.previews import PreviewStore
from ytintel.ports.quota import QuotaLedger
from ytintel.ports.youtube import YouTubeProvider
from ytintel.services.preflight import reserved

TOOL = "preview_playlist"
TOKEN_LIFETIME = timedelta(minutes=10)  # SEC-4
MAX_TITLE_CHARS = 150
MAX_CANDIDATE_IDS = 50  # ADR-0009
MAX_SEARCHES = 3
# Stop searching once this many distinct IDs are known: two full result pages is plenty for
# the solver, and every search saved is one of the day's 100.
ENOUGH_CANDIDATES = 100
_BARE_ID = re.compile(r"[A-Za-z0-9_-]{11}")


@dataclass(frozen=True, slots=True)
class PreviewResult:
    proposal: Proposal
    default_title: str
    # The raw token is shown once and never stored (SEC-6). None when there is no proposal.
    token: str | None = field(repr=False)
    expires_at: datetime | None


def _invalid(case: str) -> YtIntelError:
    return YtIntelError(ErrorCode.INVALID_INPUT, case=case)


def _validate(constraints: PlaylistConstraints) -> list[VideoId] | None:
    """Return the de-duplicated candidate IDs (or None), raising INVALID_INPUT otherwise."""
    if constraints.total_minutes <= 0:
        raise _invalid("total_minutes")
    if constraints.max_video_minutes <= 0:
        raise _invalid("max_video_minutes")
    if not tokenize(constraints.topic):
        # Nothing to search or score with; a blank query would burn a search (spike S4).
        raise _invalid("topic")

    given = constraints.candidate_video_ids
    if given is None:
        return None
    if not 1 <= len(given) <= MAX_CANDIDATE_IDS:
        raise _invalid("candidate_video_ids length")
    if not all(_BARE_ID.fullmatch(video_id) for video_id in given):
        raise _invalid("candidate_video_ids format")
    return list(dict.fromkeys(given))


def _search_queries(topic: str) -> list[str]:
    base = " ".join(topic.split())
    return [base, f"{base} tutorial", f"{base} lecture"][:MAX_SEARCHES]


def _find_candidate_ids(
    constraints: PlaylistConstraints, provider: YouTubeProvider
) -> list[VideoId]:
    pool: dict[VideoId, None] = {}
    for query in _search_queries(constraints.topic):
        found = provider.search_videos(query, max_results=50, language=constraints.language)
        pool.update(dict.fromkeys(found))
        if len(pool) >= ENOUGH_CANDIDATES:
            break
    return list(pool)


def _issue_token(
    proposal: Proposal, title: str, previews: PreviewStore, now: datetime
) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires_at = now + TOKEN_LIFETIME
    previews.save(
        PendingPreview(
            token_hash=hashlib.sha256(token.encode()).hexdigest(),
            video_ids=tuple(video.id for video in proposal.videos),
            default_title=title,
            created_at=now,
            expires_at=expires_at,
            status=TokenStatus.ISSUED,
            total_seconds=sum(video.duration_seconds for video in proposal.videos),
        )
    )
    return token, expires_at


def run(
    constraints: PlaylistConstraints,
    *,
    provider: YouTubeProvider,
    ledger: QuotaLedger,
    previews: PreviewStore,
    clock: Clock,
) -> PreviewResult:
    given_ids = _validate(constraints)
    estimate = cost_model.preview(len(constraints.candidate_video_ids or ()) or None)

    with reserved(ledger, clock, estimate, TOOL):
        ids = given_ids if given_ids is not None else _find_candidate_ids(constraints, provider)
        videos = provider.get_videos(ids) if ids else []

        topic_tokens = tokenize(constraints.topic)
        docs = {video.id: document_tokens(video) for video in videos}
        idf = build_idf([topic_tokens, *docs.values()])
        topic_vector = vectorize(topic_tokens, idf)
        candidates = [
            Candidate(video, cosine(topic_vector, vectorize(docs[video.id], idf)))
            for video in videos
        ]
        proposal = solve(candidates, constraints)

    # IDs YouTube did not return (deleted, private, never existed) count as excluded.
    missing = len(ids) - len(videos)
    proposal = replace(proposal, excluded_count=proposal.excluded_count + missing)

    title = " ".join(constraints.topic.split())[:MAX_TITLE_CHARS]
    if not proposal.videos:
        return PreviewResult(proposal, title, None, None)
    token, expires_at = _issue_token(proposal, title, previews, clock.now())
    return PreviewResult(proposal, title, token, expires_at)
