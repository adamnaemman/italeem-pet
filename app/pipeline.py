"""Pipeline: peristiwa -> folder kursus -> notifier -> state."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.config import Settings
from app.models import AcademicEvent, EventKind
from app.notifier import Notifier
from app.sources.hook import EventSource
from app.store import StateStore
from app.sync import CourseWorkspace

log = logging.getLogger(__name__)


@dataclass
class ProcessResult:
    total: int = 0
    sent: int = 0
    duplicates: int = 0
    failed: int = 0
    details: list[str] = field(default_factory=list)

    def add(self, status: str, event: AcademicEvent) -> None:
        self.details.append(f"{status:10s} {event.kind.value:12s} {event.course_code} :: {event.title}")

    @property
    def summary(self) -> str:
        return (f"jumlah={self.total} dihantar={self.sent} "
                f"pendua={self.duplicates} gagal={self.failed}")


class Pipeline:
    def __init__(self, settings: Settings, notifier: Notifier, store: StateStore) -> None:
        self.settings = settings
        self.notifier = notifier
        self.store = store

    def _workspace(self, course_code: str) -> CourseWorkspace:
        return CourseWorkspace(self.settings.courses_dir, course_code).ensure()

    def _handle_material(self, event: AcademicEvent) -> None:
        ws = self._workspace(event.course_code)
        content = event.meta.get("content")
        filename = event.meta.get("filename") or event.title
        if isinstance(content, str) and content:
            ws.save_material(filename, content.encode("utf-8"))
        else:
            ws.record_metadata(filename, {"title": event.title, "url": event.url, "source": "notifier"})

    def process(self, events: list[AcademicEvent], *, force: bool = False) -> ProcessResult:
        result = ProcessResult(total=len(events))
        for event in events:
            key = event.dedupe_key
            if not force and self.store.is_sent(key):
                result.duplicates += 1
                result.add("PENDUA", event)
                continue

            if event.kind is EventKind.MATERIAL:
                self._handle_material(event)

            if self.notifier.send_event(event):
                self.store.mark_sent(key, {"kind": event.kind.value,
                                           "course": event.course_code,
                                           "title": event.title})
                result.sent += 1
                result.add("DIHANTAR", event)
            else:
                result.failed += 1
                result.add("GAGAL", event)
                log.warning("gagal hantar notifikasi: %s", event.title)
        return result

    def run_source(self, source: EventSource, *, force: bool = False) -> ProcessResult:
        return self.process(source.fetch(), force=force)
