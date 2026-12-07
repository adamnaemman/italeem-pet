"""Antara muka sumber data sebenar (iTa'LeEm / i-Ma'luum).

PoC ini SENGAJA tidak log masuk ke mana-mana sistem. `LiveSourceStub` hanya
mendokumenkan kontrak yang perlu dilaksanakan bila sumber sebenar disambung,
dan `JsonFileSource` membolehkan kau demo guna data sebenar yang kau tangkap
secara manual (export/salin) tanpa bot menyentuh kredensial.

Prinsip:
- Baca sahaja. Tiada POST kehadiran, tiada auto-submit, tiada bypass MFA.
- Jika sesuatu sumber memerlukan login, gunakan token/sesi milik pengguna
  sendiri yang disimpan dalam .env — bukan dikikis daripada sistem.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from typing import Any

from app.models import AcademicEvent, EventKind


class EventSource(ABC):
    name = "base"

    @abstractmethod
    def fetch(self) -> list[AcademicEvent]:
        """Pulangkan peristiwa terkini. Mesti idempoten dan tidak mengubah state."""


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def event_from_dict(raw: dict[str, Any]) -> AcademicEvent:
    kind = EventKind(str(raw.get("kind", "")).lower())
    return AcademicEvent(
        kind=kind,
        course_code=str(raw["course_code"]),
        external_id=str(raw["external_id"]),
        title=str(raw.get("title", "")),
        url=raw.get("url"),
        body=str(raw.get("body", "")),
        due_at=_parse_dt(raw.get("due_at")),
        meta=raw.get("meta") or {},
    )


class JsonFileSource(EventSource):
    """Baca peristiwa dari fail JSON — paling berguna untuk demo data sebenar."""

    name = "json"

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def fetch(self) -> list[AcademicEvent]:
        data = json.loads(self.path.read_text(encoding="utf-8"))
        items = data.get("events", data) if isinstance(data, dict) else data
        return [event_from_dict(item) for item in items]


class LiveSourceStub(EventSource):
    """Tulang untuk sambungan sebenar — belum melaksanakan sebarang rangkaian."""

    name = "live"

    def __init__(self, italeem_base_url: str = "", imaluum_base_url: str = "") -> None:
        self.italeem_base_url = italeem_base_url
        self.imaluum_base_url = imaluum_base_url

    def fetch(self) -> list[AcademicEvent]:
        raise NotImplementedError(
            "Sambungan iTa'LeEm / i-Ma'luum belum dilaksanakan dalam PoC ini. "
            "Laksanakan fetch() guna sesi pengguna sendiri (baca sahaja), kemudian "
            "pulangkan senarai AcademicEvent. Tiada auto-submit kehadiran."
        )
