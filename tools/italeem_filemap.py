#!/usr/bin/env python3
"""Peta fail iTa'LeEm ke folder akademik sedia ada (dry-run).

Keluaran: data/state/filemap.json  + ringkasan percubaan padanan.
Tidak memuat turun apa-apa.
"""

from __future__ import annotations

import html
import json
import re
import sys
import unicodedata
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app import italeem_extras as ix  # noqa: E402

ACADEMIC = Path(r"D:\10_ACADEMIC\IIUM-life")
OUT = PROJECT_ROOT / "data" / "state" / "filemap.json"
STOP = {"week", "topic", "chapter", "general", "resources", "resource", "lecture",
        "lectures", "reading", "readings", "class", "course", "info", "the", "and",
        "for", "with", "part", "notes", "note", "video", "videos", "intro", "introduction"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def course_code(shortname: str) -> str:
    code = (shortname or "").split(" SEM")[0]
    return code.split("_")[0].strip()


def find_course_dir(code: str) -> Path | None:
    """Cari folder kursus dalam semua semester: <SEM>\<CODE>."""
    for sem in sorted(ACADEMIC.iterdir() if ACADEMIC.exists() else []):
        if not sem.is_dir() or not re.match(r"^\dY\dS$", sem.name):
            continue
        for d in sem.iterdir():
            if d.is_dir() and norm(d.name) == norm(code):
                return d
    return None


def clean_section(s: str) -> str:
    s = html.unescape(s or "")
    for bad in ("\u2022", "\t", "\u2013", "\u2014", "\u00a0"):
        s = s.replace(bad, " ")
    return re.sub(r"\s+", " ", s).strip(" -:")


def folders(course_dir: Path) -> list[Path]:
    return [d for d in course_dir.iterdir() if d.is_dir() and not d.name.startswith("_")]


def number_of(section: str) -> tuple[str, int] | None:
    n = norm(section)
    for kind, pat in (("week", r"\bweek\s*0?(\d{1,2})\b"),
                      ("topic", r"\btopic\s*0?(\d{1,2})\b"),
                      ("ch", r"\bch(?:apter)?\s*0?(\d{1,2})\b")):
        m = re.search(pat, n)
        if m:
            return kind, int(m.group(1))
    return None


def find_section_dir(course_dir: Path, section: str) -> tuple[Path | None, str]:
    """Padan seksyen Moodle -> folder sedia ada: minggu/topik/chapter dahulu, kemudian kata kunci."""
    sec = clean_section(section)
    if not sec:
        return None, "empty"
    cands = folders(course_dir)
    num = number_of(sec)

    if num:
        kind, value = num
        for d in cands:
            n = norm(d.name)
            if kind == "week" and re.search(rf"\bweek\s*-?\s*0?{value}\b", n):
                return d, "week-number"
            if kind == "topic" and (re.search(rf"\btopic\s*-?\s*0?{value}\b", n)
                                    or re.match(rf"^0?{value}\b", n)):
                return d, "topic-number"
            if kind == "ch" and re.search(rf"\bch\s*-?\s*0?{value}\b", n):
                return d, "chapter-number"

    sec_tokens = {t for t in norm(sec).split() if len(t) >= 4 and t not in STOP}
    if sec_tokens:
        best_count = 0
        best_dir: Path | None = None
        best_hits = ""
        for d in cands:
            name = re.sub(r"^\d+[_ .-]*", "", d.name)
            f_tokens = {t for t in norm(name).split() if len(t) >= 4 and t not in STOP}
            overlap = sec_tokens & f_tokens
            if len(overlap) > best_count:
                best_count, best_dir, best_hits = len(overlap), d, ",".join(sorted(overlap))
        if best_dir is not None:
            return best_dir, f"keyword:{best_hits}"

    return None, "no-match"


def main() -> int:
    data = ix.files(limit=500)
    rows = []
    matched_course = matched_section = 0
    missing_courses: dict[str, int] = {}
    how_counts: dict[str, int] = {}
    stats_no_match: dict[tuple[str, str], int] = {}

    for f in data["files"]:
        code = course_code(f["course"])
        cdir = find_course_dir(code)
        if not cdir:
            missing_courses[f["course"]] = missing_courses.get(f["course"], 0) + 1
            rows.append({**f, "target": None, "status": "no_course_dir"})
            continue
        matched_course += 1
        section = clean_section(f["section"] or "")
        sdir, how = find_section_dir(cdir, section)
        kind = how.split(":")[0]
        if sdir is None:
            safe = re.sub(r'[<>:"/\\|?*]+', "-", section or "umum").strip()[:80] or "umum"
            target = cdir / "_italeem" / safe
            stats_no_match[(f["course"], section)] = stats_no_match.get((f["course"], section), 0) + 1
        else:
            matched_section += 1
            target = sdir
        how_counts[kind] = how_counts.get(kind, 0) + 1
        fname = re.sub(r'[<>:"/\\|?*]+', "-", f["file"] or f"{f['name']}.url")
        rows.append({**f, "section": section, "target": str(target / fname), "status": kind})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")

    total = len(rows)
    print(f"jumlah fail: {total}")
    print(f"kursus ada folder: {matched_course}/{total}")
    print(f"seksyen padan folder sedia ada: {matched_section}/{total}")
    print(f"akan guna folder _italeem (baharu): {total - matched_section - sum(missing_courses.values())}")
    if missing_courses:
        print("kursus TIADA folder lokal:")
        for k, v in sorted(missing_courses.items()):
            print(f"   {k}  ({v} fail)")
    print("cara padanan:")
    for k, v in sorted(how_counts.items(), key=lambda kv: -kv[1]):
        print(f"   {k:<14} {v}")
    if stats_no_match:
        print("seksyen tanpa padanan (masuk _italeem/):")
        for (c, s), n in sorted(stats_no_match.items(), key=lambda kv: -kv[1])[:10]:
            print(f"   {c[:14]:<16} {s[:50]:<52} {n} fail")
    print("\ncontoh 8 padanan:")
    for r in rows[:8]:
        print(f"   [{r['status']:<15}] {r['course'][:14]:<16} {str(r['target'])[:96]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
