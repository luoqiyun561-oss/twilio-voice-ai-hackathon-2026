from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


class BrainStore:
    """Small SQLite-backed store for per-caller NPC memory."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS callers (
                    caller_key TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=5)
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def load(self, caller_key: str) -> dict | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT state_json FROM callers WHERE caller_key = ?",
                (caller_key,),
            ).fetchone()
        if row is None:
            return None
        data = json.loads(row[0])
        if not isinstance(data, dict):
            raise ValueError("Stored caller state is not an object")
        return data

    def save(self, caller_key: str, state: dict) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
        with self._connection() as conn:
            conn.execute(
                """
                INSERT INTO callers (caller_key, state_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(caller_key) DO UPDATE SET
                    state_json = excluded.state_json,
                    updated_at = excluded.updated_at
                """,
                (caller_key, payload, now),
            )

    def delete(self, caller_key: str) -> None:
        with self._connection() as conn:
            conn.execute("DELETE FROM callers WHERE caller_key = ?", (caller_key,))
