"""PreviewStore on SQLite (SEC-4, BR-4, DATA-4). Only the token's hash ever reaches disk."""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from ytintel.adapters.storage.db import Database, from_epoch, to_epoch
from ytintel.domain.models import PendingPreview, TokenStatus, VideoId

KEEP_AFTER_CLOSE = timedelta(hours=24)  # DATA-4
_SHA256_HEX = re.compile(r"[0-9a-f]{64}")


class SqlitePreviewStore:
    def __init__(self, db: Database) -> None:
        self._db = db

    def save(self, preview: PendingPreview) -> None:
        # A raw token passed here by mistake must not be written to disk.
        if not _SHA256_HEX.fullmatch(preview.token_hash):
            raise ValueError("token_hash must be a SHA-256 hex digest")
        created = to_epoch(preview.created_at)
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE pending_preview SET status = ?, closed_at = ? WHERE status = ?",
                (TokenStatus.REPLACED.value, created, TokenStatus.ISSUED.value),
            )
            conn.execute(
                "INSERT INTO pending_preview (token_hash, video_ids, default_title,"
                " created_at, expires_at, status, closed_at, total_seconds)"
                " VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
                (
                    preview.token_hash,
                    json.dumps(list(preview.video_ids)),
                    preview.default_title,
                    created,
                    to_epoch(preview.expires_at),
                    TokenStatus.ISSUED.value,
                    preview.total_seconds,
                ),
            )

    def get(self, token_hash: str) -> PendingPreview | None:
        """The stored row. An expired preview may still say ISSUED: compare expires_at."""
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT video_ids, default_title, created_at, expires_at, status,"
                " total_seconds FROM pending_preview WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
        if row is None:
            return None
        video_ids, title, created_at, expires_at, status, total_seconds = row
        return PendingPreview(
            token_hash=token_hash,
            video_ids=tuple(VideoId(v) for v in json.loads(video_ids)),
            default_title=title,
            created_at=from_epoch(created_at),
            expires_at=from_epoch(expires_at),
            status=TokenStatus(status),
            total_seconds=total_seconds,
        )

    def consume(self, token_hash: str, now: datetime) -> bool:
        with self._db.connect() as conn:
            changed = conn.execute(
                "UPDATE pending_preview SET status = ?, closed_at = ? "
                "WHERE token_hash = ? AND status = ? AND expires_at > ?",
                (
                    TokenStatus.USED.value,
                    to_epoch(now),
                    token_hash,
                    TokenStatus.ISSUED.value,
                    to_epoch(now),
                ),
            ).rowcount
        return changed == 1

    def purge(self, now: datetime) -> int:
        with self._db.connect() as conn:
            return conn.execute(
                "DELETE FROM pending_preview WHERE COALESCE(closed_at, expires_at) <= ?",
                (to_epoch(now - KEEP_AFTER_CLOSE),),
            ).rowcount
