"""Spesifikasi tool iTa'LeEm — satu sumber untuk MCP server dan plugin Hermes.

Setiap entri: nama, keterangan (yang dilihat model), skema parameter JSON, dan status.
`status = "planned"` bermaksud tool belum dilaksanakan; adapter tidak mendaftarkannya.
Dengan cara ini MCP (`mcp_server.py`) dan plugin (`plugins/italeem/`) tidak boleh
bercanggah skema.
"""

from __future__ import annotations

NO_ARGS = {"type": "object", "properties": {}, "additionalProperties": False}

_REFRESH = {"type": "boolean", "default": False,
            "description": "Bypass cache dan ambil semula dari iTa'LeEm."}

TOOL_SPECS: list[dict] = [
    # ---------------------------------------------------------- sedia ada
    {
        "name": "italeem_status",
        "status": "ready",
        "description": ("Semak token iTa'LeEm: identiti, sitename, release Moodle, jumlah kursus. "
                        "Baca sahaja."),
        "parameters": NO_ARGS,
    },
    {
        "name": "italeem_courses",
        "status": "ready",
        "description": "Senarai kursus semester semasa (id, kod, nama penuh).",
        "parameters": NO_ARGS,
    },
    {
        "name": "italeem_assignments",
        "status": "ready",
        "description": ("Senarai assignment. only_missing_due=true pulangkan hanya assignment "
                        "yang TIADA due date (kesilapan pensyarah)."),
        "parameters": {
            "type": "object",
            "properties": {
                "only_missing_due": {"type": "boolean", "default": False},
                "refresh": _REFRESH,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_changes",
        "status": "ready",
        "description": ("Item baharu (fail/folder/assignment) sejak scan lepas berbanding state "
                        "lokal. update_state=true jadikan scan ini baseline baharu."),
        "parameters": {
            "type": "object",
            "properties": {"update_state": {"type": "boolean", "default": False}},
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_attendance",
        "status": "ready",
        "description": ("Status kehadiran per kursus: sesi DIBUKA sekarang (boleh diisi), sudah "
                        "ditanda, sudah ditutup, akan datang. Perlu cookie sesi ITALEEM_COOKIE."),
        "parameters": {
            "type": "object",
            "properties": {"refresh": _REFRESH},
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_report",
        "status": "ready",
        "description": ("Ringkasan: assignment tanpa due date + sesi kehadiran yang dibuka "
                        "sekarang + pengumuman baharu (bila tersedia)."),
        "parameters": NO_ARGS,
    },
    # ---------------------------------------------------------- v0.2
    {
        "name": "italeem_auth",
        "status": "ready",
        "description": ("Kesihatan kredensial: token sah?, cookie sesi sah?, dan tool mana yang "
                        "degradasi (attendance perlukan cookie, selebihnya token)."),
        "parameters": {
            "type": "object",
            "properties": {"refresh": _REFRESH},
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_submissions",
        "status": "ready",
        "description": ("Status penghantaran setiap assignment: new/submitted, grading, extension "
                        "due, tarikh hantar, dan fail yang dimuat naik. Kesan 'belum hantar' "
                        "walaupun assignment wujud."),
        "parameters": {
            "type": "object",
            "properties": {
                "course_code": {"type": "string", "description": "Tapis satu kursus (pilihan)"},
                "only_pending": {"type": "boolean", "default": False},
                "refresh": _REFRESH,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_deadlines",
        "status": "ready",
        "description": ("Semua tarikh akhir (assignment + kuiz) tersusun, dengan baki hari dan "
                        "status hantar. Menggantikan duedate epoch mentah."),
        "parameters": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "default": 30, "minimum": 1, "maximum": 365},
                "include_past": {"type": "boolean", "default": False},
                "include_submitted": {"type": "boolean", "default": False,
                                      "description": "Sertakan status hantar (lebih perlahan)."},
                "refresh": _REFRESH,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_announcements",
        "status": "ready",
        "description": ("Pengumuman pensyarah dari forum Announcements (termasuk ulasan baharu "
                        "pada diskusi lama). Ini tempat 'kelas dibatalkan' diumumkan."),
        "parameters": {
            "type": "object",
            "properties": {
                "course_code": {"type": "string"},
                "since_days": {"type": "integer", "default": 14, "minimum": 1, "maximum": 365},
                "refresh": _REFRESH,
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "italeem_files",
        "status": "ready",
        "description": ("Senarai fail sebenar dalam resource/folder kursus: nama, saiz, tarikh, "
                        "pautan muat turun. Jawab 'apa dalam folder itu'."),
        "parameters": {
            "type": "object",
            "properties": {
                "course_code": {"type": "string"},
                "section": {"type": "string"},
                "since_days": {"type": "integer", "minimum": 1, "maximum": 365},
                "kind": {"type": "string", "enum": ["resource", "folder", "url"]},
                "limit": {"type": "integer", "default": 200, "minimum": 1, "maximum": 500},
                "refresh": _REFRESH,
            },
            "additionalProperties": False,
        },
    },
]


def ready_specs() -> list[dict]:
    return [s for s in TOOL_SPECS if s["status"] == "ready"]


def planned_specs() -> list[dict]:
    return [s for s in TOOL_SPECS if s["status"] != "ready"]
