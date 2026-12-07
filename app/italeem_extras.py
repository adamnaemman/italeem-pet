"""Tool v0.2: submissions (status hantar) dan deadlines (tarikh akhir tersusun).

Diasingkan daripada italeem_client.py supaya fail utama kekal fokus pada bacaan asas;
kedua-duanya menggunakan klien yang sama (ws, courses, assignments) dan cache TTL.
"""

from __future__ import annotations

import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from app import italeem_client as ic
from app import italeem_overrides as ov
from app.italeem_errors import ItaleemError

TZ = timezone(timedelta(hours=8))  # MYT
ASSIGN_MODULES = ("assign",)
DEADLINE_MODULES = ("assign", "quiz")


# ------------------------------------------------------------------ util
def iso(ts: int | None) -> str | None:
    if not ts:
        return None
    return datetime.fromtimestamp(int(ts), tz=TZ).isoformat()


def days_left(ts: int | None) -> int | None:
    if not ts:
        return None
    return math.ceil((int(ts) - time.time()) / 86400)


def _match_course(shortname: str, wanted: str | None) -> bool:
    if not wanted:
        return True
    norm = wanted.upper().replace("_", " ").replace("-", " ")
    return norm.split()[0] in shortname.upper().replace("_", " ").replace("-", " ")


def _submission_files(sub: dict) -> list[dict]:
    out = []
    for plugin in sub.get("plugins") or []:
        for area in plugin.get("fileareas") or []:
            for f in area.get("files") or []:
                url = f.get("fileurl") or ""
                out.append({
                    "name": f.get("filename"),
                    "size": int(f.get("filesize") or 0),
                    "modified": iso(f.get("timemodified")),
                    "url": url.split("?")[0] if url else None,  # buang token dalam URL
                })
    return out


# ------------------------------------------------------------------ submissions
def submissions(course_code: str | None = None, only_pending: bool = False,
                refresh: bool = False) -> dict:
    courses = ic.courses()
    ids = [c["id"] for c in courses]
    rows: list[dict] = []
    errors: list[dict] = []

    targets = [a for a in ic.assignments(ids) if _match_course(a["course"], course_code)]

    def fetch(a: dict):
        try:
            return a, ic.ws("mod_assign_get_submission_status", assignid=a["id"], _refresh=refresh), None
        except ItaleemError as exc:
            return a, None, str(exc)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(fetch, targets))

    for a, st, err in results:
        if err or st is None:
            errors.append({"assignment": a["name"], "error": err or "tiada data"})
            continue

        last = st.get("lastattempt") or {}
        sub = last.get("submission") or {}
        status = sub.get("status") or "new"
        ext = last.get("extensionduedate") or 0
        due = ext or a["duedate"]
        attachments = []
        intro = (st.get("assignmentdata") or {}).get("attachments") or {}
        intro_files = intro.get("intro", []) if isinstance(intro, dict) else []
        for f in intro_files:
            attachments.append({"name": f.get("filename"), "size": int(f.get("filesize") or 0),
                                "url": (f.get("fileurl") or "").split("?")[0] or None})

        entry = {
            "course": a["course"],
            "assignment": a["name"],
            "cmid": a["cmid"],
            "assign_id": a["id"],
            "status": status,
            "pending": status == "new",
            "due": iso(due),
            "extension_due": iso(ext) if ext else None,
            "days_left": days_left(due),
            "overdue": bool(due) and due < time.time() and status == "new",
            "grading": last.get("gradingstatus") or "notgraded",
            "graded": bool(last.get("graded")),
            "extension_granted": bool(ext),
            "can_submit": bool(last.get("cansubmit")),
            "submitted_at": iso(sub.get("timemodified")) if status != "new" else None,
            "files": _submission_files(sub),
            "attachments": attachments,
            "url": a["url"],
        }
        if only_pending and not entry["pending"]:
            continue
        rows.append(entry)

    rows.sort(key=lambda r: (r["due"] or "9999", r["course"]))
    pending = [r for r in rows if r["pending"]]
    return {
        "count": len(rows),
        "pending": len(pending),
        "overdue": sum(1 for r in rows if r["overdue"]),
        "submissions": rows,
        "errors": errors,
    }


# ------------------------------------------------------------------ deadlines
def _quiz_deadlines(course_ids: list[int]) -> list[dict]:
    try:
        data = ic.ws("mod_quiz_get_quizzes_by_courses",
                     **{f"courseids[{i}]": cid for i, cid in enumerate(course_ids)})
    except ItaleemError:
        return []
    out = []
    for q in data.get("quizzes", []):
        ts = q.get("timeclose") or 0
        if not ts:
            continue
        out.append({
            "sort": int(ts),
            "kind": "quiz",
            "course": (q.get("course") if isinstance(q.get("course"), str) else "") or "",
            "course_id": q.get("course"),
            "name": q.get("name"),
            "cmid": q.get("coursemodule"),
            "url": f"{ic.BASE}/mod/quiz/view.php?id={q.get('coursemodule')}"
            if q.get("coursemodule") else None,
            "time_open": iso(q.get("timeopen")),
        })
    return out


def _normalise_name(name: str) -> str:
    n = (name or "").strip().lower()
    for suffix in (" closes", " is due", " due", " (due date)", " (close)"):
        if n.endswith(suffix):
            n = n[: -len(suffix)]
    return n


def deadlines(days: int = 30, include_past: bool = False, refresh: bool = False,
              include_submitted: bool = False) -> dict:
    now = int(time.time())
    start = now - (7 * 86400 if include_past else 900)
    end = now + int(days) * 86400

    events = ic.ws("core_calendar_get_action_events_by_timesort",
                   timesortfrom=start, timesortto=end, limitnum=50, _refresh=refresh)

    rows = []
    for e in events.get("events", []):
        module = (e.get("modulename") or "").lower()
        if module not in DEADLINE_MODULES:
            continue
        ts = int(e.get("timesort") or 0)
        course = (e.get("course") or {}).get("shortname", "")
        rows.append({
            "sort": ts,
            "kind": module,
            "course": course,
            "name": e.get("name"),
            "cmid": (e.get("instance") if module else None),
            "url": e.get("url"),
            "date": iso(ts),
            "days_left": days_left(ts),
            "past": ts < now,
        })

    # kuiz yang tiada dalam kalendar (timeclose wujud tetapi tiada event)
    seen = {(r["name"] or "").strip().lower() for r in rows}
    courses = ic.courses()
    course_names = {c["id"]: c.get("shortname", "") for c in courses}
    for q in _quiz_deadlines([c["id"] for c in courses]):
        if (q["name"] or "").strip().lower() in seen:
            continue
        if q["sort"] < start or q["sort"] > end:
            continue
        q["course"] = q["course"] or course_names.get(q.get("course_id"), "")
        rows.append({
            "sort": q["sort"],
            "kind": "quiz",
            "course": q["course"],
            "name": q["name"],
            "cmid": q["cmid"],
            "url": q["url"],
            "date": iso(q["sort"]),
            "days_left": days_left(q["sort"]),
            "past": q["sort"] < now,
        })

    # status hantar: hanya jika diminta (elak 16 panggilan tambahan setiap kali)
    submitted_map: dict[tuple[str, str], bool] = {}
    if include_submitted:
        try:
            sub = submissions()
            for s in sub["submissions"]:
                submitted_map[(s["course"], _normalise_name(s["assignment"]))] = not s["pending"]
        except ItaleemError:
            pass

    for r in rows:
        r["submitted"] = submitted_map.get((r["course"], _normalise_name(r["name"]))) \
            if include_submitted else None

    # buang pendua (cth "Quiz for Topic 1" dan "Quiz for Topic 1 closes")
    deduped: list[dict] = []
    seen_keys: set[tuple[str, str]] = set()
    for r in rows:
        key = (r["course"], _normalise_name(r["name"]))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        deduped.append(r)
    rows = deduped

    # M5a: guna due peribadi jika ada (kekal due kursus dalam medan berasingan)
    for r in rows:
        o = ov.get(r.get("course", ""), r.get("name", ""))
        r["course_due"] = iso(r["sort"])
        if o:
            try:
                my_ts = int(datetime.fromisoformat(o["my_due"]).timestamp())
            except ValueError:
                my_ts = r["sort"]
            r["my_due"] = o["my_due"]
            r["override_note"] = o.get("note", "")
            r["effective_ts"] = my_ts
        else:
            r["my_due"] = None
            r["override_note"] = ""
            r["effective_ts"] = r["sort"]
        r["effective_days_left"] = days_left(r["effective_ts"])
        r["date"] = iso(r["effective_ts"])

    rows.sort(key=lambda r: r["effective_ts"])
    for r in rows:
        r.pop("sort", None)
        r["days_left"] = r.get("effective_days_left")

    return {
        "window_days": days,
        "count": len(rows),
        "next": rows[0] if rows else None,
        "deadlines": rows,
    }

# ------------------------------------------------------------------ announcements
def _forum_course_map() -> dict[int, str]:
    return {c["id"]: c.get("shortname", "") for c in ic.courses()}


def announcements(course_code: str | None = None, since_days: int = 14,
                  refresh: bool = False) -> dict:
    courses = ic.courses()
    ids = [c["id"] for c in courses]
    course_names = {c["id"]: c.get("shortname", "") for c in courses}

    forums = ic.ws("mod_forum_get_forums_by_courses",
                   **{f"courseids[{i}]": v for i, v in enumerate(ids)}, _refresh=refresh)

    targets = [
        f for f in forums
        if (f.get("type") == "news" or "announce" in (f.get("name") or "").lower())
        and _match_course(course_names.get(f.get("course"), ""), course_code)
    ]

    cutoff = time.time() - since_days * 86400
    rows: list[dict] = []
    warnings: list[str] = []

    for f in targets:
        if int(f.get("numdiscussions") or 0) == 0:
            continue
        try:
            data = ic.ws("mod_forum_get_forum_discussions", forumid=f["id"],
                         page=-1, perpage=50, _refresh=refresh)
        except ItaleemError as exc:
            warnings.append(f"{f.get('name')} (course {f.get('course')}): {exc}")
            continue
        for d in data.get("discussions", []):
            ts = int(d.get("timemodified") or d.get("created") or 0)
            if ts < cutoff:
                continue
            rows.append({
                "course": course_names.get(f.get("course"), ""),
                "forum": f.get("name"),
                "discussion": d.get("name"),
                "author": d.get("userfullname"),
                "posted": iso(d.get("created")),
                "modified": iso(d.get("timemodified")),
                "unread": int(d.get("numunread") or 0),
                "pinned": bool(d.get("pinned")),
                "state": f"forum:{d.get('discussion')}:{ts}",
                "url": f"{ic.BASE}/mod/forum/discuss.php?d={d.get('discussion')}",
            })

    rows.sort(key=lambda r: r["modified"] or "", reverse=True)
    return {
        "window_days": since_days,
        "forums_scanned": len(targets),
        "forums_with_posts": sum(1 for f in targets if int(f.get("numdiscussions") or 0) > 0),
        "count": len(rows),
        "announcements": rows,
        "warnings": warnings,
    }


# ------------------------------------------------------------------ files
def files(course_code: str | None = None, section: str | None = None,
          since_days: int | None = None, kind: str | None = None,
          limit: int = 200, refresh: bool = False) -> dict:
    courses = [c for c in ic.courses() if _match_course(c.get("shortname", ""), course_code)]
    cutoff = (time.time() - since_days * 86400) if since_days else 0
    rows: list[dict] = []
    warnings: list[str] = []

    for c in courses:
        try:
            sections = ic.ws("core_course_get_contents", courseid=c["id"], _refresh=refresh)
        except ItaleemError as exc:
            warnings.append(f"{c.get('shortname')}: {exc}")
            continue
        for sec in sections:
            sec_name = sec.get("name") or ""
            if section and section.lower() not in sec_name.lower():
                continue
            for m in sec.get("modules", []):
                mod = m.get("modname")
                if kind and mod != kind:
                    continue
                if mod not in ("resource", "folder", "url"):
                    continue
                contents = m.get("contents") or []
                if not contents and m.get("url"):
                    rows.append({
                        "course": c.get("shortname"),
                        "section": sec_name,
                        "module": mod,
                        "name": m.get("name"),
                        "file": None,
                        "size": 0,
                        "modified": None,
                        "url": m.get("url"),
                        "downloadable": False,
                    })
                for ct in contents:
                    ts = int(ct.get("timemodified") or 0)
                    if ts < cutoff:
                        continue
                    rows.append({
                        "course": c.get("shortname"),
                        "section": sec_name,
                        "module": mod,
                        "name": m.get("name"),
                        "file": ct.get("filename"),
                        "size": int(ct.get("filesize") or 0),
                        "modified": iso(ts),
                        "url": (ct.get("fileurl") or "").split("?")[0] or None,
                        "downloadable": ct.get("type") == "file",
                    })

    rows.sort(key=lambda r: r["modified"] or "", reverse=True)
    total = len(rows)
    rows = rows[:limit]
    return {
        "count": total,
        "returned": len(rows),
        "courses": len(courses),
        "files": rows,
        "warnings": warnings,
    }
