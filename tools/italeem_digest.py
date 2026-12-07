#!/usr/bin/env python3
"""Digest iTa'LeEm: satu mesej ringkas untuk Telegram (atau stdout).

Isi (ikut keutamaan):
  1. Kehadiran yang DIBUKA sekarang (perlu klik sendiri)
  2. Assignment belum hantar + tarikh akhir terdekat
  3. Assignment tanpa due date (silap pensyarah)
  4. Pengumuman baharu sejak digest lepas
  5. Nota kesihatan kredensial (kalau ada yang degradasi)

Guna:
    python tools/italeem_digest.py --dry-run          # cetak sahaja
    python tools/italeem_digest.py --send             # hantar ke Telegram (.env)
    python tools/italeem_digest.py --days 7 --since-days 3 --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app import italeem_auth as ia  # noqa: E402
from app import italeem_extras as ix  # noqa: E402
from app.config import load_settings  # noqa: E402
from app.italeem_errors import ItaleemError  # noqa: E402
from app.notifier import build_notifier  # noqa: E402

STATE = PROJECT_ROOT / "data" / "state" / "digest-state.json"


def load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"seen_announcements": [], "last_run": None}


def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def build_digest(days: int = 7, since_days: int = 3, update_state: bool = False) -> tuple[str, dict]:
    """Pulangkan (teks HTML Telegram, ringkasan untuk state)."""
    state = load_state()
    seen = set(state.get("seen_announcements", []))
    lines: list[str] = []
    summary = {"attendance_open": 0, "pending": 0, "overdue": 0,
               "no_due": 0, "new_announcements": 0, "deadline_count": 0}

    auth = ia.check(refresh=True)

    # 1) kehadiran terbuka
    if auth.cookie_valid:
        try:
            att = ix.ic.attendance_all()
            open_now = [(co["course"], r) for co in att.get("courses", []) for r in co.get("open", [])]
            if open_now:
                lines.append("<b>🖐️ Kehadiran dibuka sekarang</b>")
                for course, r in open_now:
                    lines.append(f"• <b>{course}</b> — {r['date']} {r['time']}")
                lines.append("<i>Sahkan sendiri di iTa'LeEm; bot tidak menanda kehadiran.</i>")
                summary["attendance_open"] = len(open_now)
        except ItaleemError:
            pass
    else:
        lines.append("<i>⚠️ Kehadiran tidak disemak — sesi cookie tamat.</i>")

    # 2) submission belum hantar + tarikh akhir
    try:
        subs = ix.submissions()
    except ItaleemError as exc:
        subs = {"submissions": [], "pending": 0, "overdue": 0, "errors": [str(exc)]}

    pending = [s for s in subs["submissions"] if s["pending"]]
    summary["pending"] = len(pending)
    summary["overdue"] = subs["overdue"]
    no_due = [s for s in pending if not s["due"]]
    summary["no_due"] = len(no_due)

    soon = [s for s in pending if s["due"] and (s["days_left"] or 0) <= days]
    if soon:
        lines.append("<b>⏳ Belum hantar</b>")
        for s in soon[:8]:
            flag = "‼️" if s["overdue"] or (s["days_left"] or 0) <= 1 else "•"
            lines.append(f"{flag} <b>{s['course'].split(' SEM')[0]}</b> — {s['assignment']} "
                         f"({s['days_left']}h, {str(s['due'])[:10]})")

    if no_due:
        lines.append("<b>❗ Assignment tanpa due date</b> (silap pensyarah — semak sendiri)")
        for s in no_due[:5]:
            lines.append(f"• {s['course'].split(' SEM')[0]} — {s['assignment']}")

    # 3) tarikh akhir (assign + kuiz)
    try:
        dl = ix.deadlines(days=days)
        summary["deadline_count"] = dl["count"]
        if dl["deadlines"] and not soon:
            lines.append("<b>📅 Tarikh akhir terdekat</b>")
            for r in dl["deadlines"][:6]:
                lines.append(f"• {str(r['date'])[:10]} ({r['days_left']}h) {r['kind']} — {r['name'][:50]}")
    except ItaleemError:
        pass

    # 4) pengumuman baharu
    try:
        ann = ix.announcements(since_days=since_days)
        fresh = [a for a in ann["announcements"] if a["state"] not in seen]
        if fresh:
            lines.append("<b>📢 Pengumuman baharu</b>")
            for a in fresh[:5]:
                lines.append(f"• {a['course'].split(' SEM')[0]}: {a['discussion'][:60]}")
            summary["new_announcements"] = len(fresh)
        if update_state:
            seen |= {a["state"] for a in ann["announcements"]}
    except ItaleemError:
        pass

    # 5) kesihatan kredensial
    if not auth.token_valid:
        lines.insert(0, "<b>🔴 Token iTa'LeEm tamat</b> — jalankan tools/italeem_token_from_session.py")
    elif not auth.cookie_valid:
        lines.append("<i>Nota: cookie sesi tamat — attendance tidak disemak sehingga login semula.</i>")

    if not lines:
        lines.append("✅ Tiada perkara baharu untuk iTa'LeEm hari ini.")

    header = f"<b>iTa'LeEm — {datetime.now():%d %b %Y}</b>"
    text = "\n".join([header, ""] + lines)

    if update_state:
        state["seen_announcements"] = sorted(seen)[-500:]
        state["last_run"] = datetime.now().isoformat(timespec="seconds")
        save_state(state)

    return text, summary


def main() -> int:
    ap = argparse.ArgumentParser(description="Digest iTa'LeEm")
    ap.add_argument("--days", type=int, default=7, help="tetingkap tarikh akhir (hari)")
    ap.add_argument("--since-days", type=int, default=3, help="tetingkap pengumuman baharu")
    ap.add_argument("--dry-run", action="store_true", help="cetak sahaja")
    ap.add_argument("--send", action="store_true", help="hantar ke Telegram")
    ap.add_argument("--json", action="store_true", help="cetak ringkasan JSON")
    ap.add_argument("--update-state", action="store_true",
                    help="tandakan pengumuman sebagai sudah dilaporkan")
    args = ap.parse_args()

    text, summary = build_digest(days=args.days, since_days=args.since_days,
                                 update_state=args.update_state)

    if args.dry_run or not args.send:
        print(text.replace("<b>", "**").replace("</b>", "**").replace("<i>", "_").replace("</i>", "_"))
        if args.json:
            print(json.dumps(summary, ensure_ascii=False))
        return 0

    settings = load_settings()
    if not settings.telegram_enabled:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID tiada dalam .env — guna --dry-run", file=sys.stderr)
        return 2
    notifier = build_notifier(settings, "telegram")
    ok = notifier.send_text(text)
    print(json.dumps({"sent": ok, **summary}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
