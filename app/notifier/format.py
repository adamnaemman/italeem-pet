"""Pemformat mesej Telegram (HTML) untuk setiap jenis peristiwa."""

from __future__ import annotations

from html import escape

from app.models import AcademicEvent, EventKind

KIND_LABEL = {
    EventKind.MATERIAL: "📚 Bahan baharu",
    EventKind.ANNOUNCEMENT: "📢 Pengumuman",
    EventKind.DEADLINE: "⏰ Tarikh akhir",
    EventKind.ATTENDANCE: "🖐️ Kehadiran dibuka",
}

ATTENDANCE_DISCLAIMER = (
    "Pengesahan manual diperlukan. Buka pautan di atas dan sahkan sendiri. "
    "Bot ini tidak pernah menghantar borang kehadiran secara automatik."
)


def _line(label: str, value: str) -> str:
    return f"<b>{escape(label)}:</b> {escape(value)}"


def format_event(event: AcademicEvent) -> str:
    parts = [
        f"{KIND_LABEL.get(event.kind, '🔔 Peristiwa')} — <b>{escape(event.course_code)}</b>",
        _line("Tajuk", event.title),
    ]
    if event.due_at:
        parts.append(_line("Tarikh akhir", event.due_at.strftime("%d %b %Y, %H:%M")))
    if event.body:
        parts.append(escape(event.body.strip()[:400]))
    if event.url:
        parts.append(f'🔗 <a href="{escape(event.url, quote=True)}">Buka pautan</a>')
    if event.kind is EventKind.ATTENDANCE:
        parts.append(f"⚠️ <i>{escape(ATTENDANCE_DISCLAIMER)}</i>")
    return "\n".join(parts)
