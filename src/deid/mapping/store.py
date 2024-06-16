"""Encrypted mapping store for re-identification."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet


class MappingStore:
    """Stores original-to-replacement mappings in SQLite with optional encryption."""

    def __init__(self, db_path: Path, encryption_key: bytes | None = None):
        self.db_path = db_path
        self._encryption_key = encryption_key
        self._fernet = Fernet(encryption_key) if encryption_key else None
        self._conn = sqlite3.connect(str(db_path))
        self._init_db()

    def _init_db(self):
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS mappings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                original_value TEXT NOT NULL,
                replacement_value TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                score REAL,
                created_at TEXT NOT NULL
            )
        """)
        self._conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_session ON mappings(session_id)
        """)
        self._conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_replacement ON mappings(replacement_value)
        """)
        self._conn.commit()

    def save_mappings(self, session_id: str, mappings: list[dict]):
        """Save a list of mappings from a de-identification run."""
        now = datetime.now(timezone.utc).isoformat()
        rows = []
        for m in mappings:
            original = m["original"]
            if self._fernet:
                original = self._fernet.encrypt(original.encode()).decode()
            rows.append((
                session_id,
                original,
                m["replacement"],
                m["entity_type"],
                m.get("score", 0.0),
                now,
            ))

        self._conn.executemany(
            "INSERT INTO mappings (session_id, original_value, replacement_value, entity_type, score, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
        self._conn.commit()

    def re_identify(self, text: str, session_id: str | None = None) -> str:
        """Replace pseudonymized values back to originals in text."""
        query = "SELECT replacement_value, original_value FROM mappings"
        params = ()
        if session_id:
            query += " WHERE session_id = ?"
            params = (session_id,)

        # Order by replacement length descending to avoid partial replacements
        query += " ORDER BY LENGTH(replacement_value) DESC"

        rows = self._conn.execute(query, params).fetchall()

        result = text
        for replacement, original in rows:
            if self._fernet:
                original = self._fernet.decrypt(original.encode()).decode()
            result = result.replace(replacement, original)

        return result

    def get_sessions(self) -> list[dict]:
        """List all de-identification sessions."""
        rows = self._conn.execute(
            "SELECT DISTINCT session_id, MIN(created_at), COUNT(*) FROM mappings GROUP BY session_id ORDER BY MIN(created_at) DESC"
        ).fetchall()
        return [
            {"session_id": r[0], "created_at": r[1], "mapping_count": r[2]}
            for r in rows
        ]

    @staticmethod
    def generate_key() -> bytes:
        """Generate a new Fernet encryption key."""
        return Fernet.generate_key()

    def close(self):
        self._conn.close()
