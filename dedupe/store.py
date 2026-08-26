"""SQLite persistence for scan results."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    root TEXT NOT NULL,
    started_at TEXT NOT NULL,
    min_bytes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id INTEGER NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    size INTEGER NOT NULL,
    digest TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_files_scan_digest ON files(scan_id, digest);
"""


class ScanStore:
    """Thin wrapper around a sqlite database holding scan rows."""

    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(SCHEMA)

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "ScanStore":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def record_scan(self, root: Path, min_bytes: int) -> int:
        """Insert a scan row and return its id."""
        started = datetime.now(timezone.utc).isoformat(timespec="seconds")
        cursor = self.connection.execute(
            "INSERT INTO scans (root, started_at, min_bytes) VALUES (?, ?, ?)",
            (str(root), started, min_bytes),
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def add_files(self, scan_id: int, rows) -> int:
        """Bulk insert (path, size, digest) rows and return the count added."""
        payload = [(scan_id, str(path), size, digest) for path, size, digest in rows]
        self.connection.executemany(
            "INSERT INTO files (scan_id, path, size, digest) VALUES (?, ?, ?, ?)",
            payload,
        )
        self.connection.commit()
        return len(payload)

    def duplicate_groups(self, scan_id: int) -> list[sqlite3.Row]:
        """Return digest groups with more than one copy, biggest win first."""
        return list(
            self.connection.execute(
                """
                SELECT digest, size, COUNT(*) AS copies,
                       size * (COUNT(*) - 1) AS reclaimable
                FROM files
                WHERE scan_id = ?
                GROUP BY digest, size
                HAVING COUNT(*) > 1
                ORDER BY reclaimable DESC, digest
                """,
                (scan_id,),
            )
        )

    def total_reclaimable(self, scan_id: int) -> int:
        """Sum reclaimable bytes across duplicate groups for one scan."""
        row = self.connection.execute(
            """
            SELECT COALESCE(SUM(size * (copies - 1)), 0) AS total
            FROM (
                SELECT size, COUNT(*) AS copies
                FROM files
                WHERE scan_id = ?
                GROUP BY digest, size
                HAVING COUNT(*) > 1
            )
            """,
            (scan_id,),
        ).fetchone()
        return int(row["total"])
