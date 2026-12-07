"""Cache TTL berasaskan SQLite untuk panggilan iTa'LeEm.

Sebab: `attendance_all()` mengambil 16 kursus + 4 halaman attendance setiap panggilan.
Tool submissions (16 panggilan) dan announcements (18 panggilan) akan menambah lagi.
Cache menjadikan poll masa kelas 3 panggilan, bukan 40.

Guna:
    cache = Cache(path)
    payload = cache.get("contents:1863")            # None jika tiada/luput
    cache.set("contents:1863", data, ttl=900)
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any


class Cache:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # check_same_thread=False: tool submissions memanggil ws() dari ThreadPoolExecutor
        self._conn = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS cache ("
            " key TEXT PRIMARY KEY, payload TEXT NOT NULL,"
            " fetched_at INTEGER NOT NULL, ttl INTEGER NOT NULL)"
        )
        self._conn.commit()

    # ---------------------------------------------------------------- API
    def get(self, key: str) -> Any | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT payload, fetched_at, ttl FROM cache WHERE key = ?", (key,)
            ).fetchone()
        if not row:
            return None
        payload, fetched_at, ttl = row
        if ttl > 0 and time.time() - fetched_at > ttl:
            return None
        try:
            return json.loads(payload)
        except json.JSONDecodeError:
            return None

    def set(self, key: str, payload: Any, ttl: int) -> None:
        with self._lock:
            self._conn.execute(
            "INSERT INTO cache(key, payload, fetched_at, ttl) VALUES (?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET payload=excluded.payload,"
            " fetched_at=excluded.fetched_at, ttl=excluded.ttl",
                (key, json.dumps(payload, ensure_ascii=False), int(time.time()), int(ttl)),
            )
            self._conn.commit()

    def get_or_set(self, key: str, ttl: int, producer):
        hit = self.get(key)
        if hit is not None:
            return hit
        value = producer()
        self.set(key, value, ttl)
        return value

    def invalidate(self, prefix: str = "") -> int:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM cache WHERE key LIKE ?", (f"{prefix}%",)
            )
            self._conn.commit()
            return cur.rowcount

    def purge_expired(self) -> int:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM cache WHERE ttl > 0 AND (? - fetched_at) > ttl",
                (int(time.time()),),
            )
            self._conn.commit()
            return cur.rowcount

    def stats(self) -> dict:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
            fresh = self._conn.execute(
                "SELECT COUNT(*) FROM cache WHERE ttl = 0 OR (? - fetched_at) <= ttl",
                (int(time.time()),),
            ).fetchone()[0]
            oldest = self._conn.execute("SELECT MIN(fetched_at) FROM cache").fetchone()[0]
        return {"entries": total, "fresh": fresh, "oldest": oldest}

    def close(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass
