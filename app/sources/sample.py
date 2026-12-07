"""Peristiwa contoh untuk demo 2-3 minit di hadapan pensyarah."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models import AcademicEvent, EventKind


def build_sample_events(course_code: str = "BIIT3304") -> list[AcademicEvent]:
    now = datetime.now(timezone.utc)
    return [
        AcademicEvent(
            kind=EventKind.MATERIAL,
            course_code=course_code,
            external_id="sample-material-001",
            title="Slide Kuliah 7 — Data Modelling.pdf",
            url="https://italeem.iium.edu.my/",
            body="Fail baharu dimuat naik ke folder kursus.",
            meta={
                "size": "2.4 MB",
                "uploaded_by": "Pensyarah",
                "filename": "Slides_Kuliah_07_Data_Modelling.txt",
                "content": (
                    "PoC iTa'LeEm — salinan contoh bahan kuliah.\n"
                    "Fail sebenar akan dimuat turun oleh adapter sumber, bukan di sini.\n"
                ),
            },
        ),
        AcademicEvent(
            kind=EventKind.ANNOUNCEMENT,
            course_code=course_code,
            external_id="sample-announce-001",
            title="Kelas minggu depan dipindah ke makmal 3",
            url="https://italeem.iium.edu.my/",
            body="Kelas Khamis 10 pagi berpindah ke Makmal 3, aras 2.",
        ),
        AcademicEvent(
            kind=EventKind.DEADLINE,
            course_code=course_code,
            external_id="sample-deadline-001",
            title="Laporan Projek Sulam (kumpulan)",
            due_at=now + timedelta(days=5, hours=3),
            url="https://italeem.iium.edu.my/",
            body="Muat naik laporan PDF sebelum tarikh akhir.",
        ),
        AcademicEvent(
            kind=EventKind.ATTENDANCE,
            course_code=course_code,
            external_id="sample-attendance-001",
            title="Kehadiran kuliah dibuka (sila sahkan sendiri)",
            url="https://imaluum.iium.edu.my/",
            body="Slot kehadiran dibuka untuk 30 minit. Semakan dibuat secara manual.",
        ),
    ]


class SampleSource:
    """Sumber palsu yang mengembalikan peristiwa contoh."""

    name = "sample"

    def __init__(self, course_code: str = "BIIT3304", with_material: bool = True) -> None:
        self.course_code = course_code
        self.with_material = with_material

    def fetch(self) -> list[AcademicEvent]:
        return build_sample_events(self.course_code)
