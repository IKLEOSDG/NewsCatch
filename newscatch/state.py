from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path
from typing import Optional


class StateStore:
    def __init__(self, path: Path):
        self.path = path
        self._init()

    def _init(self) -> None:
        conn = sqlite3.connect(self.path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS seen (
                    url TEXT PRIMARY KEY,
                    first_seen_utc TEXT NOT NULL,
                    last_fetch_utc TEXT,
                    status TEXT,
                    http_status INTEGER,
                    error TEXT
                );
                """
            )
            conn.commit()
        finally:
            conn.close()

    def has(self, url: str) -> bool:
        conn = sqlite3.connect(self.path)
        try:
            row = conn.execute("SELECT 1 FROM seen WHERE url = ? LIMIT 1", (url,)).fetchone()
            return row is not None
        finally:
            conn.close()

    def mark_seen(self, url: str) -> None:
        now = dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
        conn = sqlite3.connect(self.path)
        try:
            conn.execute(
                "INSERT OR IGNORE INTO seen(url, first_seen_utc, status) VALUES(?, ?, ?)",
                (url, now, "seen"),
            )
            conn.commit()
        finally:
            conn.close()

    def mark_fetch(
        self,
        url: str,
        status: str,
        http_status: Optional[int] = None,
        error: Optional[str] = None,
    ) -> None:
        now = dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
        conn = sqlite3.connect(self.path)
        try:
            conn.execute(
                """
                INSERT INTO seen(url, first_seen_utc, last_fetch_utc, status, http_status, error)
                VALUES(?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    last_fetch_utc=excluded.last_fetch_utc,
                    status=excluded.status,
                    http_status=excluded.http_status,
                    error=excluded.error
                """,
                (url, now, now, status, http_status, error),
            )
            conn.commit()
        finally:
            conn.close()
