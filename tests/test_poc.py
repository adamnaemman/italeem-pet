"""Ujian pantas PoC — jalankan: python -m pytest -q"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.config import Settings
from app.models import AcademicEvent, EventKind
from app.notifier.console import ConsoleNotifier
from app.notifier.format import format_event
from app.notifier.telegram import TelegramNotifier
from app.pipeline import Pipeline
from app.sources.sample import build_sample_events
from app.store import StateStore
from app.sync import CourseWorkspace, normalise_course_code


@pytest.fixture()
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "data")


def test_normalise_course_code():
    assert normalise_course_code("biit 3304") == "BIIT3304"
    assert normalise_course_code("BICS/4340") == "BICS4340"
    with pytest.raises(ValueError):
        normalise_course_code("   ")


def test_workspace_creates_folders(settings):
    ws = CourseWorkspace(settings.courses_dir, "BIIT3304").ensure()
    assert ws.materials_dir.is_dir()
    saved = ws.save_material("nota minggu 1.pdf", b"%PDF-fake")
    assert saved.exists() and saved.read_bytes() == b"%PDF-fake"
    assert "nota_minggu_1.pdf" in ws.materials()


def test_state_dedupe(tmp_path):
    store = StateStore(tmp_path / "state")
    store.mark_sent("abc", {"title": "x"})
    assert store.is_sent("abc")
    fresh = StateStore(tmp_path / "state")
    assert fresh.is_sent("abc"), "state mesti kekal selepas dibuka semula"
    fresh.reset()
    assert not StateStore(tmp_path / "state").is_sent("abc")


def test_pipeline_does_not_resend(settings):
    notifier = ConsoleNotifier()
    store = StateStore(settings.state_dir)
    pipeline = Pipeline(settings, notifier, store)
    events = build_sample_events("BIIT3304")

    first = pipeline.process(events)
    assert first.sent == len(events)
    assert first.duplicates == 0

    second = pipeline.process(events)
    assert second.sent == 0
    assert second.duplicates == len(events)


def test_attendance_message_is_manual_only():
    event = AcademicEvent(
        kind=EventKind.ATTENDANCE,
        course_code="BIIT3304",
        external_id="att-1",
        title="Kehadiran dibuka",
        url="https://imaluum.iium.edu.my/",
    )
    text = format_event(event)
    assert "Pengesahan manual" in text
    assert "tidak pernah menghantar borang kehadiran" in text
    assert "imaluum" in text


def test_attendance_auto_submit_is_refused(monkeypatch, tmp_path):
    monkeypatch.setenv("ATTENDANCE_AUTO_SUBMIT", "true")
    from app.config import load_settings
    with pytest.raises(ValueError):
        load_settings(tmp_path / "tiada.env")


def test_telegram_notifier_uses_injected_bot():
    class FakeBot:
        def __init__(self):
            self.calls = []

        def send_message(self, chat_id, text, **kwargs):
            self.calls.append((chat_id, text, kwargs))
            return {"ok": True}

    bot = FakeBot()
    notifier = TelegramNotifier("token-dummy", "12345", bot=bot)
    event = AcademicEvent(
        kind=EventKind.MATERIAL,
        course_code="BIIT3304",
        external_id="m-1",
        title="Slide 7",
        discovered_at=datetime.now(timezone.utc),
    )
    assert notifier.send_event(event)
    assert bot.calls and bot.calls[0][0] == "12345"
    assert bot.calls[0][2]["parse_mode"] == "HTML"
