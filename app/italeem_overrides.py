"""Override due date peribadi (M5a).

Adam boleh sasarkan tarikh sendiri lebih awal daripada Moodle — contoh Lab 4 due 11 Dis
tetapi dia nak siap 10 Dis. Fail ini TIDAK menulis balik ke iTa'LeEm; ia hanya lapisan
lokal yang dibaca oleh tool `italeem_deadlines` dan sync kalendar.

Format data/state/overrides.json:
{
  "items": {
     "<course>|<nama item>": {"my_due": "2026-12-10T22:00:00+08:00", "note": "siap awal"}
  }
}
Kunci menggunakan nama dinormalisasi (huruf kecil, suffix 'is due'/'closes' dibuang).
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _path() -> Path:
    env = os.getenv("DATA_DIR")
    root = Path(env) if env else PROJECT_ROOT / "data"
    return root / "state" / "overrides.json"


def normalise(value: str) -> str:
    n = (value or "").strip().lower()
    for suffix in (" closes", " is due", " due", " (due date)", " (close)"):
        if n.endswith(suffix):
            n = n[: -len(suffix)]
    return n


def key(course: str, name: str) -> str:
    return f"{normalise(course)}|{normalise(name)}"


def load() -> dict:
    p = _path()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            data.setdefault("items", {})
            return data
        except json.JSONDecodeError:
            pass
    return {"items": {}}


def save(data: dict) -> Path:
    p = _path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def get(course: str, name: str) -> dict | None:
    return load()["items"].get(key(course, name))


def set_override(course: str, name: str, my_due: str, note: str = "") -> dict:
    datetime.fromisoformat(my_due)  # sahkan format
    data = load()
    data["items"][key(course, name)] = {"my_due": my_due, "note": note}
    save(data)
    return data["items"][key(course, name)]


def remove(course: str, name: str) -> bool:
    data = load()
    k = key(course, name)
    if k in data["items"]:
        del data["items"][k]
        save(data)
        return True
    return False
