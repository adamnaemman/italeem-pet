"""Klien iTa'LeEm: kursus, kandungan, assignment, kehadiran.

Dua laluan akses:
  * token web service  -> JSON, stabil (ITALEEM_TOKEN)
  * cookie sesi        -> HTML modul attendance (ITALEEM_COOKIE), kerana fungsi
    attendance TIADA dalam senarai fungsi web service yang dibenarkan.

Baca sahaja. Tiada POST yang mengubah apa-apa dalam iTa'LeEm.
"""

from __future__ import annotations

import os
import re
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
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


from app.italeem_cache import Cache
from app.italeem_errors import (
    ItaleemAuthError,
    ItaleemCookieError,
    ItaleemError,
    ItaleemNetworkError,
    ItaleemPermissionError,
    ItaleemTokenError,
)

# cache global (satu fail SQLite di data/state/cache.db)
_CACHE: Cache | None = None


def cache() -> Cache:
    global _CACHE
    if _CACHE is None:
        env = os.getenv("DATA_DIR")
        root = Path(env) if env else PROJECT_ROOT / "data"
        _CACHE = Cache(root / "state" / "cache.db")
    return _CACHE


# TTL (saat) per fungsi web service
TTL = {
    "core_webservice_get_site_info": 3600,
    "core_enrol_get_users_courses": 21600,
    "core_course_get_contents": 900,
    "mod_assign_get_assignments": 600,
    "mod_assign_get_submission_status": 300,
    "core_calendar_get_action_events_by_timesort": 600,
    "mod_forum_get_forums_by_courses": 600,
    "mod_forum_get_forum_discussions": 600,
    "mod_quiz_get_quizzes_by_courses": 900,
    "core_files_get_files": 900,
}

_last_call = [0.0]
MIN_INTERVAL = 0.25  # ~4 request/s


def _throttle() -> None:
    now = time.time()
    wait = MIN_INTERVAL - (now - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.time()


def _token() -> str:
    tok = os.getenv("ITALEEM_TOKEN", "").strip()
    if not tok:
        raise ItaleemError("ITALEEM_TOKEN kosong dalam .env")
    return tok


def _cookie() -> str:
    return os.getenv("ITALEEM_COOKIE", "").strip()


def ws(function: str, **kwargs):
    """Panggil fungsi web service Moodle, dengan cache TTL + ralat bertaip.

    Kunci khas (dibuang sebelum dihantar): `_refresh=True` bypass cache,
    `_ttl=<saat>` override TTL.
    """
    params = dict(kwargs)
    refresh = bool(params.pop("_refresh", False))
    ttl_override = params.pop("_ttl", None)
    ttl = TTL.get(function, 300) if ttl_override is None else int(ttl_override)
    key = f"{function}:{abs(hash((tuple(sorted(params.items())))))}"

    if not refresh and ttl > 0:
        hit = cache().get(key)
        if hit is not None:
            return hit

    payload = dict(params)
    payload.update({"wstoken": _token(), "wsfunction": function, "moodlewsrestformat": "json"})

    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            _throttle()
            r = requests.post(f"{BASE}/webservice/rest/server.php", data=payload, timeout=60)
        except requests.RequestException as exc:
            last_exc = ItaleemNetworkError(f"{function}: {exc}")
            time.sleep(1.5 * (attempt + 1))
            continue

        try:
            data = r.json()
        except ValueError:
            raise ItaleemNetworkError(f"{function}: balasan bukan JSON (HTTP {r.status_code})")

        if isinstance(data, dict) and data.get("errorcode"):
            code = str(data.get("errorcode"))
            msg = f"{function}: {code} — {data.get('message')}"
            if code in ("invalidtoken", "accessexception", "servicerequireslogin"):
                raise ItaleemTokenError(msg)
            if code in ("nopermissions", "required_capability_exception"):
                raise ItaleemPermissionError(msg)
            if code == "invalidrecord":
                raise ItaleemError(msg)
            raise ItaleemError(msg)

        if ttl > 0:
            cache().set(key, data, ttl)
        return data

    raise last_exc or ItaleemError(f"{function}: gagal selepas 3 percubaan")


# ---------------- bacaan melalui token ----------------
def site_info() -> dict:
    return ws("core_webservice_get_site_info")


def courses() -> list[dict]:
    me = site_info()
    rows = ws("core_enrol_get_users_courses", userid=me["userid"])
    return [{"id": c["id"], "shortname": c.get("shortname", ""),
             "fullname": c.get("fullname", ""), "visible": c.get("visible")} for c in rows]


def course_modules(course_ids: list[int]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for cid in course_ids:
        try:
            sections = ws("core_course_get_contents", courseid=cid)
        except ItaleemError:
            out[cid] = []
            continue
        mods = []
        for sec in sections:
            for m in sec.get("modules", []):
                mods.append({
                    "cmid": m.get("cmid") or m.get("id"),
                    "modname": m.get("modname"),
                    "name": m.get("name"),
                    "url": m.get("url"),
                    "timemodified": m.get("timemodified") or 0,
                    "section": sec.get("name"),
                })
        out[cid] = mods
    return out


def assignments(course_ids: list[int]) -> list[dict]:
    if not course_ids:
        return []
    params = {f"courseids[{i}]": cid for i, cid in enumerate(course_ids)}
    data = ws("mod_assign_get_assignments", **params)
    rows = []
    for co in data.get("courses", []):
        for a in co.get("assignments", []):
            rows.append({
                "course": co.get("shortname", ""),
                "courseid": co.get("id"),
                "id": a.get("id"),
                "name": a.get("name"),
                "duedate": a.get("duedate") or 0,
                "cutoffdate": a.get("cutoffdate") or 0,
                "cmid": a.get("cmid"),
                "url": f"{BASE}/mod/assign/view.php?id={a.get('cmid')}" if a.get("cmid") else None,
            })
    return rows


# ---------------- bacaan melalui cookie ----------------
def _session() -> requests.Session:
    raw = _cookie()
    if not raw:
        raise ItaleemCookieError("ITALEEM_COOKIE kosong — jalankan tools/italeem_login_window.py lalu login")
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    for chunk in raw.split(";"):
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            s.cookies.set_cookie(requests.cookies.create_cookie(
                domain=HOST, path="/", name=k.strip(), value=v.strip(), secure=True))
    return s


def attendance_sessions(cmid: int, sess: requests.Session | None = None,
                        _refresh: bool = False) -> list[dict]:
    key = f"attendance:{cmid}"
    if not _refresh:
        hit = cache().get(key)
        if hit is not None:
            return hit

    s = sess or _session()
    r = s.get(f"{BASE}/mod/attendance/view.php?id={cmid}", timeout=45)
    if "login/index.php" in r.url:
        raise ItaleemCookieError("cookie sesi tamat — buka tools/italeem_login_window.py dan login semula")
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
            # Sesi hanya boleh diisi bila pensyarah membuka tetingkap: Moodle paparkan
            # pautan/butang "Submit attendance" (attendance.php?sessid=...).
            hrefs = [a.get("href", "") for a in tr.find_all("a", href=True)]
            actionable = any("sessid=" in h for h in hrefs)
            rows.append({
                "date": m.group(1) if m else raw_date,
                "time": m.group(2) if m else "",
                "desc": cells[idx.get("description", 1)] if len(cells) > 1 else "",
                "status": cells[idx["status"]],
                "points": cells[idx["points"]] if "points" in idx and len(cells) > idx["points"] else "",
                "remark": cells[idx["remarks"]] if "remarks" in idx and len(cells) > idx["remarks"] else "",
                "open_now": actionable,
            })
    cache().set(key, rows, 120)
    return rows


def classify(rows: list[dict]) -> dict:
    """Status sebenar sesi attendance.

    Nota penting: tanda '?' BUKAN bermakna pelajar terlepas. Sesi hanya boleh diisi
    dalam tetingkap yang dibuka pensyarah. Jadi:
      open    -> ada butang/pautan submit SEKARANG (satu-satunya yang perlu tindakan)
      marked  -> sudah ditanda
      closed  -> tiada pautan tindakan (belum dibuka / sudah ditutup)
      upcoming-> tarikh akan datang tanpa pautan
    """
    today = datetime.now().date()
    out = {"open": [], "marked": [], "closed": [], "upcoming": []}
    for r in rows:
        try:
            d = datetime.strptime(r["date"], "%a %d %b %Y").date()
        except ValueError:
            continue
        entry = {**r, "date_iso": d.isoformat()}
        if r.get("open_now"):
            out["open"].append(entry)
        elif r["status"] not in ("?", "", "-"):
            out["marked"].append(entry)
        elif d > today:
            out["upcoming"].append(entry)
        else:
            out["closed"].append(entry)
    return out


def attendance_all() -> dict:
    cs = courses()
    mods = course_modules([c["id"] for c in cs])
    by_id = {c["id"]: c for c in cs}
    result = {"courses": [], "error": ""}
    sess = None
    for cid, items in mods.items():
        for m in items:
            if m.get("modname") != "attendance" or not m.get("cmid"):
                continue
            try:
                if sess is None:
                    sess = _session()
                rows = attendance_sessions(m["cmid"], sess)
            except ItaleemError as exc:
                result["error"] = str(exc)
                return result
            result["courses"].append({
                "course": by_id[cid]["shortname"],
                "name": m["name"],
                "cmid": m["cmid"],
                "url": f"{BASE}/mod/attendance/view.php?id={m['cmid']}",
                **classify(rows),
            })
    return result


# ---------------- state / diff ----------------
def state_path() -> Path:
    env = os.getenv("DATA_DIR")
    root = Path(env) if env else PROJECT_ROOT / "data"
    return root / "state" / "italeem-state.json"


def load_state() -> dict:
    p = state_path()
    if p.exists():
        try:
            return __import__("json").loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"items": {}, "first_run": True}


def save_state(state: dict) -> Path:
    import json
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def snapshot(course_ids: list[int] | None = None, update_state: bool = False) -> dict:
    import time
    cs = courses()
    ids = course_ids or [c["id"] for c in cs]
    mods = course_modules(ids)
    asg = assignments(ids)
    by_id = {c["id"]: c for c in cs}

    flat = []
    for cid, items in mods.items():
        for m in items:
            flat.append({"id": f"{cid}:{m['cmid']}", "course": by_id.get(cid, {}).get("shortname", ""),
                         "modname": m["modname"], "name": m["name"], "url": m["url"],
                         "timemodified": m["timemodified"], "section": m["section"]})
    for a in asg:
        flat.append({"id": f"assign:{a['id']}", "course": a["course"], "modname": "assign",
                     "name": a["name"], "url": a["url"], "timemodified": 0, "section": None})

    state = load_state()
    prev = state.get("items", {})
    new_items = [f for f in flat if f["id"] not in prev]
    first_run = state.get("first_run", False)

    if update_state:
        now = int(time.time())
        state["items"] = {**prev, **{f["id"]: {"seed": now, "modname": f["modname"], "name": f["name"]}
                                     for f in flat}}
        state["first_run"] = False
        state["last_scan"] = datetime.now(timezone.utc).isoformat()
        save_state(state)

    return {
        "user": {"name": (site_info() or {}).get("fullname"), "courses": len(cs)},
        "counts": {"courses": len(cs), "modules": len(flat), "assignments": len(asg)},
        "assignments_without_due": [{"course": a["course"], "name": a["name"], "url": a["url"]}
                                    for a in asg if not a["duedate"]],
        "new_items": [] if first_run else new_items,
        "first_run": first_run,
        "updated_state": update_state,
    }
