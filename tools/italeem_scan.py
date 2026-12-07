#!/usr/bin/env python3
"""Scan iTa'LeEm: assignment tanpa due date, fail/folder baharu, kehadiran belum ditanda.

Sumber:
- token web service (ITALEEM_TOKEN)  -> kursus, kandungan, assignment  (JSON, stabil)
- cookie sesi (ITALEEM_COOKIE)       -> halaman modul attendance        (HTML, kerana
  fungsi attendance TIADA dalam senarai fungsi web service yang dibenarkan)

Guna:
    python tools/italeem_scan.py                 # lapor + simpan state
    python tools/italeem_scan.py --json out.json # simpan laporan penuh
    python tools/italeem_scan.py --quiet         # ringkas (untuk cron)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

BASE = os.getenv("ITALEEM_BASE", "https://italeemc.iium.edu.my").rstrip("/")
HOST = BASE.split("://", 1)[1]
TOKEN = os.getenv("ITALEEM_TOKEN", "")
COOKIE = os.getenv("ITALEEM_COOKIE", "")
STATE = PROJECT_ROOT / "data" / "state" / "italeem-state.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


# ---------- web service ----------
def ws(function: str, **params):
    params.update({"wstoken": TOKEN, "wsfunction": function, "moodlewsrestformat": "json"})
    r = requests.post(f"{BASE}/webservice/rest/server.php", data=params, timeout=60)
    data = r.json()
    if isinstance(data, dict) and data.get("errorcode"):
        raise RuntimeError(f"{function}: {data.get('errorcode')} {data.get('message')}")
    return data


# ---------- cookie session ----------
def session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    for chunk in COOKIE.split(";"):
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            s.cookies.set_cookie(requests.cookies.create_cookie(
                domain=HOST, path="/", name=k.strip(), value=v.strip(), secure=True))
    return s


def attendance_sessions(sess: requests.Session, cmid: int) -> list[dict]:
    r = sess.get(f"{BASE}/mod/attendance/view.php?id={cmid}", timeout=45)
    if "login/index.php" in r.url:
        raise RuntimeError("cookie sesi tamat — buka tools/italeem_login_window.py dan login semula")
    soup = BeautifulSoup(r.text, "lxml")
    main = soup.find(id="region-main") or soup
    rows: list[dict] = []
    for table in main.find_all("table"):
        head = [th.get_text(" ", strip=True).lower() for th in table.find_all("th")]
        if "date" not in head or "status" not in head:
            continue
        idx = {name: i for i, name in enumerate(head)}
        for tr in table.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
            if len(cells) < len(head):
                continue
            raw_date = cells[idx["date"]]
            m = re.match(r"^([A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2} \d{4})\s*(.*)$", raw_date)
            rows.append({
                "date": m.group(1) if m else raw_date,
                "time": m.group(2) if m else "",
                "desc": cells[idx.get("description", 1)],
                "status": cells[idx["status"]],
                "points": cells[idx.get("points", 3)] if len(cells) > idx.get("points", 3) else "",
                "remark": cells[idx["remarks"]] if "remarks" in idx and len(cells) > idx["remarks"] else "",
            })
    return rows


def classify_sessions(rows: list[dict]) -> dict:
    """Pisahkan sesi mengikut tarikh: terlepas (lalu), hari ini, akan datang."""
    today = datetime.now().date()
    out = {"overdue": [], "today": [], "upcoming": [], "marked": []}
    for r in rows:
        try:
            d = datetime.strptime(r["date"], "%a %d %b %Y").date()
        except ValueError:
            continue
        entry = {**r, "_date": d.isoformat()}
        if r["status"] not in ("?", "", "-"):
            out["marked"].append(entry)
        elif d < today:
            out["overdue"].append(entry)
        elif d == today:
            out["today"].append(entry)
        else:
            out["upcoming"].append(entry)
    return out


def find_attendance_cmids(contents_cache: dict, courses: list[dict]) -> list[dict]:
    out = []
    for c in courses:
        for m in contents_cache.get(c["id"], []):
            if m.get("modname") == "attendance":
                cmid = m.get("cmid") or m.get("id")
                if cmid:
                    out.append({"course": c.get("shortname", ""), "courseid": c["id"],
                                "cmid": cmid, "name": m.get("name")})
    return out


# ---------- state ----------
def load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"items": {}, "first_run": True}


def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="tulis laporan penuh ke fail ini")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    if not TOKEN:
        print("ITALEEM_TOKEN kosong — jalankan tools/italeem_token_from_session.py", file=sys.stderr)
        return 2

    me = ws("core_webservice_get_site_info")
    courses = ws("core_enrol_get_users_courses", userid=me["userid"])
    course_by_id = {c["id"]: c for c in courses}

    contents_cache: dict[int, list[dict]] = {}
    modules_flat: list[dict] = []
    for c in courses:
        try:
            sections = ws("core_course_get_contents", courseid=c["id"])
        except RuntimeError as exc:
            print(f"  (langkau {c.get('shortname')}: {exc})")
            continue
        mods = []
        for sec in sections:
            for m in sec.get("modules", []):
                mods.append(m)
                modules_flat.append({
                    "course": c.get("shortname", ""),
                    "id": f"{c['id']}:{m.get('cmid') or m.get('id')}",
                    "modname": m.get("modname"),
                    "name": m.get("name"),
                    "url": m.get("url"),
                    "timemodified": m.get("timemodified") or 0,
                    "section": sec.get("name"),
                })
        contents_cache[c["id"]] = mods

    # assignment
    param = {f"courseids[{i}]": cid for i, cid in enumerate(course_by_id)}
    assignments = []
    if param:
        data = ws("mod_assign_get_assignments", **param)
        for co in data.get("courses", []):
            for a in co.get("assignments", []):
                assignments.append({
                    "course": co.get("shortname", ""),
                    "id": f"assign:{a['id']}",
                    "name": a["name"],
                    "duedate": a.get("duedate") or 0,
                    "cutoffdate": a.get("cutoffdate") or 0,
                    "cmid": a.get("cmid"),
                })

    # kehadiran (perlu cookie)
    attendance = []
    cookie_error = ""
    if COOKIE:
        sess = session()
        try:
            for a in find_attendance_cmids(contents_cache, courses):
                rows = attendance_sessions(sess, a["cmid"])
                att_entry = {**a, "sessions": rows, **classify_sessions(rows)}
                attendance.append(att_entry)
        except RuntimeError as exc:
            cookie_error = str(exc)
    else:
        cookie_error = "ITALEEM_COOKIE kosong — kehadiran tidak disemak"

    # state / diff
    state = load_state()
    prev = state.get("items", {})
    now = int(time.time())
    new_items = []
    for m in modules_flat:
        if m["id"] not in prev:
            new_items.append(m)
    for a in assignments:
        if a["id"] not in prev:
            new_items.append({"course": a["course"], "id": a["id"], "modname": "assign",
                              "name": a["name"], "timemodified": 0, "url": None, "section": None})
    first_run = state.get("first_run", False)

    state["items"] = {**prev,
                      **{m["id"]: {"seed": now, "modname": m["modname"], "name": m["name"]}
                         for m in modules_flat},
                      **{a["id"]: {"seed": now, "modname": "assign", "name": a["name"]}
                         for a in assignments}}
    state["first_run"] = False
    state["last_scan"] = datetime.now(timezone.utc).isoformat()
    save_state(state)

    no_due = [a for a in assignments if not a["duedate"]]

    report = {
        "user": {"name": me.get("fullname"), "userid": me.get("userid"),
                 "site": me.get("sitename"), "release": me.get("release")},
        "scanned_at": datetime.now(timezone.utc).isoformat(),
        "courses": len(courses),
        "assignments": assignments,
        "assignments_without_due": no_due,
        "modules": modules_flat,
        "attendance": attendance,
        "new_items": [] if first_run else new_items,
        "cookie_error": cookie_error,
    }
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    if not args.quiet:
        print(f"iTa'LeEm — {me.get('fullname')} (userid {me.get('userid')}), {len(courses)} kursus")
        print(f"Assignment: {len(assignments)} jumlah · TANPA due date: {len(no_due)}")
        for a in no_due:
            print(f"   [tiada due date] {a['course']} :: {a['name']}")
        if attendance:
            print("Kehadiran:")
            for att in attendance:
                terlepas = att.get("overdue", [])
                hari_ini = att.get("today", [])
                akan = att.get("upcoming", [])
                tanda = len(att.get("marked", []))
                print(f"   {att['course']} :: {att['name']} — {len(att['sessions'])} sesi | "
                      f"ditanda {tanda} · TERLEPAS {len(terlepas)} · hari ini {len(hari_ini)} · akan datang {len(akan)}")
                for r in terlepas:
                    print(f"        ‼ TERLEPAS: {r['date']} {r['time']}")
                for r in hari_ini:
                    print(f"        ▶ HARI INI: {r['date']} {r['time']} — perlu sahkan")
        elif cookie_error:
            print(f"Kehadiran: tidak disemak — {cookie_error}")
        if first_run:
            print(f"Baseline disimpan ({len(modules_flat)} modul, {len(assignments)} assignment).")
        else:
            print(f"Item baharu sejak scan lepas: {len(new_items)}")
            for m in new_items[:15]:
                print(f"   + {m['course']} :: {m.get('modname')} :: {m.get('name')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
