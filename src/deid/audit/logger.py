"""Audit logging for de-identification operations."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class AuditLog:
    """Tracks all de-identification operations for HIPAA compliance."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._conn = sqlite3.connect(str(db_path))
        self._init_db()

    def _init_db(self):
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                operation TEXT NOT NULL,
                input_path TEXT,
                output_path TEXT,
                input_hash TEXT,
                output_hash TEXT,
                entities_found INTEGER,
                entities_transformed INTEGER,
                mode TEXT,
                encrypted INTEGER DEFAULT 0
            )
        """)
        self._conn.commit()

    def log_operation(
        self,
        session_id: str,
        operation: str,
        input_path: str | None = None,
        output_path: str | None = None,
        input_hash: str | None = None,
        output_hash: str | None = None,
        entities_found: int = 0,
        entities_transformed: int = 0,
        mode: str = "pseudonymize",
        encrypted: bool = False,
    ):
        self._conn.execute(
            """INSERT INTO audit_log
               (session_id, timestamp, operation, input_path, output_path,
                input_hash, output_hash, entities_found, entities_transformed,
                mode, encrypted)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                session_id,
                datetime.now(timezone.utc).isoformat(),
                operation,
                input_path,
                output_path,
                input_hash,
                output_hash,
                entities_found,
                entities_transformed,
                mode,
                1 if encrypted else 0,
            ),
        )
        self._conn.commit()

    def get_entries(self, limit: int = 50) -> list[dict]:
        rows = self._conn.execute(
            "SELECT session_id, timestamp, operation, input_path, output_path, entities_found, entities_transformed, mode, encrypted FROM audit_log ORDER BY timestamp DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {
                "session_id": r[0],
                "timestamp": r[1],
                "operation": r[2],
                "input_path": r[3],
                "output_path": r[4],
                "entities_found": r[5],
                "entities_transformed": r[6],
                "mode": r[7],
                "encrypted": bool(r[8]),
            }
            for r in rows
        ]

    def close(self):
        self._conn.close()


def file_hash(path: Path) -> str:
    """SHA-256 hash of a file's contents."""
    return hashlib.sha256(path.read_bytes()).hexdigest()
