"""State store: rekod apa yang sudah dinotifikasi, supaya tiada notifikasi berulang."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class StateStore:
    """Simpan rekod dalam data/state/sent.json (tulis atomik)."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.state_dir / "sent.json"
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"version": 1, "sent": {}}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {"version": 1, "sent": {}}
        raw.setdefault("sent", {})
        raw.setdefault("version", 1)
        return raw

    def _flush(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.state_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    # --- API ---
    def is_sent(self, key: str) -> bool:
        return key in self._data["sent"]

    def mark_sent(self, key: str, info: dict[str, Any] | None = None) -> None:
        self._data["sent"][key] = {
            "at": datetime.now(timezone.utc).isoformat(),
            **(info or {}),
        }
        self._flush()

    def forget(self, key: str) -> None:
        if key in self._data["sent"]:
            del self._data["sent"][key]
            self._flush()

    def reset(self) -> None:
        self._data = {"version": 1, "sent": {}}
        self._flush()

    def count(self) -> int:
        return len(self._data["sent"])

    def snapshot(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._data))
