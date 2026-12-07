#!/usr/bin/env python3
"""Segerakkan tarikh akhir iTa'LeEm ke Google Calendar (kalendar berasingan 'iTa'LeEm').

- Membaca `italeem_deadlines` (yang sudah menggabungkan override peribadi M5a)
- Menulis ke kalendar bernama **iTa'LeEm** (bukan kalendar utama)
- Idempotent: event dikenali melalui `extendedProperties.private.italeem_id`, jadi
  tarikh yang berubah dikemas kini, bukan diduplikasi
- Tidak menyentuh iTa'LeEm (baca sahaja di sebelah sana)

Guna:
    python tools/italeem_calendar.py --dry-run
    python tools/italeem_calendar.py --sync [--days 60] [--prune]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from google.oauth2.credentials import Credentials  # noqa: E402
from googleapiclient.discovery import build  # noqa: E402

from app import italeem_extras as ix  # noqa: E402
from app import italeem_overrides as ov  # noqa: E402

CAL_NAME = "iTa'LeEm"
TOKEN = Path(os.path.expanduser(
    r"~\AppData\Local\hermes\profiles\adamnaeman\google_token.json"))
CACHE = PROJECT_ROOT / "data" / "state" / "calendar-map.json"
REMINDERS = [10080, 1440, 120]  # 7 hari, 1 hari, 2 jam


def service():
    creds = Credentials.from_authorized_user_file(str(TOKEN))
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def find_calendar(svc) -> str | None:
    token = None
    while True:
        res = svc.calendarList().list(pageToken=token, maxResults=250).execute()
        for c in res.get("items", []):
            if (c.get("summary") or "").strip().lower() == CAL_NAME.lower():
                return c["id"]
        token = res.get("nextPageToken")
        if not token:
            return None


def ensure_calendar(svc, create: bool) -> str | None:
    cid = find_calendar(svc)
    if cid or not create:
        return cid
    created = svc.calendars().insert(body={
        "summary": CAL_NAME,
        "description": "Tarikh akhir iTa'LeEm (auto-sync oleh italeem-pet)",
        "timeZone": "Asia/Kuala_Lumpur",
    }).execute()
    return created["id"]


def load_map() -> dict:
    if CACHE.exists():
        try:
            return json.loads(CACHE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def save_map(data: dict) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def event_body(item: dict) -> dict:
    start = datetime.fromisoformat(item["date"])
    end = start + timedelta(minutes=15)
    course = item.get("course", "").split(" SEM")[0]
    desc_lines = [f"Kursus: {item.get('course')}", f"Jenis: {item.get('kind')}"]
    if item.get("my_due"):
        desc_lines.append(f"Due kursus: {item.get('course_due')}")
        desc_lines.append(f"Due peribadi: {item['my_due']}")
        if item.get("override_note"):
            desc_lines.append(f"Nota: {item['override_note']}")
    if item.get("url"):
        desc_lines.append(item["url"])
    desc_lines.append("Sumber: italeem-pet (baca sahaja; kehadiran tidak ditanda automatik)")
    return {
        "summary": f"⏰ {course}: {item.get('name')}"[:250],
        "description": "\n".join(desc_lines),
        "start": {"dateTime": start.isoformat(), "timeZone": "Asia/Kuala_Lumpur"},
        "end": {"dateTime": end.isoformat(), "timeZone": "Asia/Kuala_Lumpur"},
        "reminders": {"useDefault": False,
                      "overrides": [{"method": "popup", "minutes": m} for m in REMINDERS]},
        "extendedProperties": {"private": {
            "italeem_id": ov.key(item.get("course", ""), item.get("name", "")),
            "source": "italeem-pet",
        }},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Sync tarikh akhir iTa'LeEm ke Google Calendar")
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sync", action="store_true")
    ap.add_argument("--prune", action="store_true", help="padam event yang tiada lagi dalam senarai")
    args = ap.parse_args()

    data = ix.deadlines(days=args.days)
    items = data.get("deadlines", [])
    print(f"tarikh akhir dalam tetingkap {args.days} hari: {len(items)}")

    if args.dry_run or not args.sync:
        for r in items:
            tag = " (override)" if r.get("my_due") else ""
            print(f"  {str(r['date'])[:16]}  {r['kind']:<6} {r['course'].split(' SEM')[0]:<12} {r['name'][:44]}{tag}")
        return 0

    svc = service()
    cal_id = ensure_calendar(svc, create=True)
    print("kalendar:", CAL_NAME, "->", cal_id)

    mapping = load_map().get(cal_id, {})
    created = updated = 0
    for r in items:
        key = ov.key(r.get("course", ""), r.get("name", ""))
        body = event_body(r)
        existing = mapping.get(key)
        if existing:
            svc.events().patch(calendarId=cal_id, eventId=existing, body=body).execute()
            updated += 1
        else:
            ev = svc.events().insert(calendarId=cal_id, body=body).execute()
            mapping[key] = ev["id"]
            created += 1

    pruned = 0
    if args.prune:
        live = {ov.key(r.get("course", ""), r.get("name", "")) for r in items}
        for key, ev_id in list(mapping.items()):
            if key in live:
                continue
            try:
                svc.events().delete(calendarId=cal_id, eventId=ev_id).execute()
                pruned += 1
            except Exception:
                pass
            mapping.pop(key, None)

    all_map = load_map()
    all_map[cal_id] = mapping
    save_map(all_map)

    print(json.dumps({"calendar": cal_id, "created": created, "updated": updated,
                      "pruned": pruned, "total": len(items)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
