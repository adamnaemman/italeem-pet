"""Antara muka penghantar notifikasi."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.models import AcademicEvent
from app.notifier.format import format_event


class Notifier(ABC):
    """Penghantar notifikasi. Implementasi mesti selamat gagal (tak crash pipeline)."""

    name = "base"

    @abstractmethod
    def send_text(self, text: str) -> bool:
        """Hantar teks mentah. Pulangkan True jika berjaya."""

    def send_event(self, event: AcademicEvent) -> bool:
        return self.send_text(format_event(event))
