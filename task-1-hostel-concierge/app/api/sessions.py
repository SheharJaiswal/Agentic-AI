"""SQLite persistence for API conversation ownership and display history."""
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "api-sessions.sqlite"


class SessionStore:
    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(
            database_path or os.getenv("API_SESSION_DB", str(DEFAULT_DB))
        )
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    session_id TEXT PRIMARY KEY,
                    guest_id TEXT NOT NULL,
                    history_json TEXT NOT NULL DEFAULT '[]',
                    pending_approval_json TEXT,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def create(self, guest_id: str) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        session_id = str(uuid4())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversations
                    (session_id, guest_id, history_json, created_at, updated_at)
                VALUES (?, ?, '[]', ?, ?)
                """,
                (session_id, guest_id, now, now),
            )
        return self.get(session_id, guest_id)

    def get(self, session_id: str, guest_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM conversations WHERE session_id = ? AND guest_id = ?",
                (session_id, guest_id),
            ).fetchone()
        if row is None:
            return None
        return self._deserialize(row)

    def update(
        self,
        session_id: str,
        guest_id: str,
        *,
        history: list[dict[str, Any]] | None = None,
        pending_approval: dict[str, Any] | None = None,
        status: str | None = None,
    ) -> dict[str, Any] | None:
        current = self.get(session_id, guest_id)
        if current is None:
            return None
        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE conversations
                SET history_json = ?, pending_approval_json = ?, status = ?, updated_at = ?
                WHERE session_id = ? AND guest_id = ?
                """,
                (
                    json.dumps(history if history is not None else current["history"]),
                    json.dumps(pending_approval) if pending_approval is not None else None,
                    status or current["status"],
                    now,
                    session_id,
                    guest_id,
                ),
            )
        return self.get(session_id, guest_id)

    @staticmethod
    def _deserialize(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "session_id": row["session_id"],
            "history": json.loads(row["history_json"]),
            "pending_approval": (
                json.loads(row["pending_approval_json"])
                if row["pending_approval_json"]
                else None
            ),
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
