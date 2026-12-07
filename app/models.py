"""Model data ringkas untuk peristiwa akademik yang dipantau."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class EventKind(str, Enum):
    MATERIAL = "material"
    ANNOUNCEMENT = "announcement"
    DEADLINE = "deadline"
    ATTENDANCE = "attendance"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class AcademicEvent:
    """Satu peristiwa yang layak dinotifikasi.

    `external_id` ialah id stabil daripada sumber (contoh: id fail iTa'LeEm).
    Ia menjadi asas kepada `dedupe_key` supaya notifikasi tidak berulang.
    """

    kind: EventKind
    course_code: str
    external_id: str
    title: str
    url: str | None = None
    body: str = ""
    due_at: datetime | None = None
    discovered_at: datetime = field(default_factory=_utcnow)
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def dedupe_key(self) -> str:
        raw = f"{self.course_code}|{self.kind.value}|{self.external_id}".encode("utf-8")
        return hashlib.sha1(raw).hexdigest()

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "course_code": self.course_code,
            "external_id": self.external_id,
            "title": self.title,
            "url": self.url,
            "body": self.body,
            "due_at": self.due_at.isoformat() if self.due_at else None,
            "discovered_at": self.discovered_at.isoformat(),
            "meta": self.meta,
        }
