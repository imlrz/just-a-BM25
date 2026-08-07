"""SQLite persistence for raw memories."""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.bm25 import score_documents


MAX_SEARCH_RESULTS = 30


@dataclass(frozen=True)
class MessageToStore:
    role: str
    content: str
    timestamp: int | None = None


@dataclass(frozen=True)
class SearchResult:
    id: str
    content: str
    score: float
    created_at: str


class MemoryStore:
    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    request_id TEXT NOT NULL,
                    message_index INTEGER NOT NULL,
                    user_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_timestamp INTEGER,
                    created_at TEXT NOT NULL,
                    UNIQUE(request_id, message_index)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_user_id ON memories(user_id)"
            )

    def add(
        self,
        *,
        request_id: str,
        user_id: str,
        session_id: str,
        messages: list[MessageToStore],
    ) -> None:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        rows = [
            (
                f"mem_{uuid.uuid4().hex}",
                request_id,
                index,
                user_id,
                session_id,
                message.role,
                message.content,
                message.timestamp,
                _created_at(message.timestamp, now),
            )
            for index, message in enumerate(messages)
        ]
        with self._connect() as connection:
            connection.executemany(
                """
                INSERT OR IGNORE INTO memories (
                    id, request_id, message_index, user_id, session_id,
                    role, content, source_timestamp, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def search(self, *, user_id: str, query: str, top_k: int = 30) -> list[SearchResult]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, content, created_at
                FROM memories
                WHERE user_id = ?
                ORDER BY rowid ASC
                """,
                (user_id,),
            ).fetchall()

        scores = score_documents(query, [row["content"] for row in rows])
        ranked = sorted(
            zip(rows, scores),
            key=lambda item: item[1],
            reverse=True,
        )
        result_limit = min(top_k, MAX_SEARCH_RESULTS)
        return [
            SearchResult(
                id=row["id"],
                content=row["content"],
                score=score,
                created_at=row["created_at"],
            )
            for row, score in ranked[:result_limit]
            if score > 0
        ]

    def count(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS count FROM memories").fetchone()
        return int(row["count"])


def _created_at(timestamp_ms: int | None, fallback: str) -> str:
    if timestamp_ms is None:
        return fallback
    try:
        return datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc).isoformat().replace(
            "+00:00", "Z"
        )
    except (OverflowError, OSError, ValueError):
        return fallback
