#!/usr/bin/env python3
"""CLI PoC pemantauan akademik.

Contoh pantas (demo 2-3 minit):
    python run.py init --courses BIIT3304
    python run.py demo --notifier console
    python run.py demo --notifier console      # kali kedua: semua "PENDUA"
    python run.py test-telegram                # jika token dalam .env
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from app.config import load_settings
from app.logging_setup import setup_logging
from app.notifier import build_notifier
from app.pipeline import Pipeline
from app.sources import JsonFileSource, LiveSourceStub, SampleSource
from app.store import StateStore
from app.sync import CourseWorkspace, normalise_course_code


def _store(settings) -> StateStore:
    return StateStore(settings.state_dir)


def cmd_init(args, settings) -> int:
    for raw in args.courses:
        code = normalise_course_code(raw)
        ws = CourseWorkspace(settings.courses_dir, code).ensure()
        print(f"OK  {code}: {ws.materials_dir}")
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    print(f"OK  state: {settings.state_dir}")
    return 0


def cmd_demo(args, settings) -> int:
    notifier = build_notifier(settings, args.notifier)
    pipeline = Pipeline(settings, notifier, _store(settings))
    source = SampleSource(course_code=args.course)
    result = pipeline.run_source(source, force=args.force)
    print(f"\n[{notifier.name}] {result.summary}")
    for line in result.details:
        print("  " + line)
    return 0 if result.failed == 0 else 1


def cmd_poll(args, settings) -> int:
    if args.source == "sample":
        source = SampleSource(course_code=args.course)
    elif args.source == "json":
        if not args.file:
            print("--file diperlukan untuk --source json", file=sys.stderr)
            return 2
        source = JsonFileSource(Path(args.file))
    else:
        source = LiveSourceStub(settings.italeem_base_url, settings.imaluum_base_url)

    notifier = build_notifier(settings, args.notifier)
    store = _store(settings)
    pipeline = Pipeline(settings, notifier, store)

    while True:
        try:
            result = pipeline.run_source(source, force=args.force)
            print(f"[{time.strftime('%H:%M:%S')}] {source.name} {result.summary}")
        except NotImplementedError as exc:
            print(f"sumber '{source.name}' belum siap: {exc}", file=sys.stderr)
            return 3
        if args.once:
            return 0
        time.sleep(args.interval)


def cmd_status(args, settings) -> int:
    store = _store(settings)
    print(f"data dir : {settings.data_dir}")
    print(f"state    : {store.count()} peristiwa direkod")
    print(f"telegram : {'aktif' if settings.telegram_enabled else 'tidak dikonfigurasi (guna console)'}")
    courses_dir = settings.courses_dir
    if not courses_dir.exists():
        print("kursus   : (belum ada — jalankan 'init')")
        return 0
    for course in sorted(p for p in courses_dir.iterdir() if p.is_dir()):
        ws = CourseWorkspace(courses_dir, course.name).ensure()
        print(f"  - {course.name}: {len(ws.materials())} bahan")
    return 0


def cmd_reset(args, settings) -> int:
    if not args.yes:
        print("Tambah --yes untuk kosongkan state (notifikasi akan dihantar semula).")
        return 1
    _store(settings).reset()
    print("state dikosongkan.")
    return 0


def cmd_test_telegram(args, settings) -> int:
    if not settings.telegram_enabled:
        print("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID belum diisi dalam .env", file=sys.stderr)
        return 2
    notifier = build_notifier(settings, "telegram")
    ok = notifier.send_text("✅ PoC pemantauan akademik: sambungan Telegram berjaya.")
    print("dihantar" if ok else "gagal dihantar")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="PoC pemantauan akademik (iTa'LeEm & i-Ma'luum)")
    p.add_argument("--env", help="laluan fail .env alternatif")
    sub = p.add_subparsers(dest="command", required=True)

    i = sub.add_parser("init", help="cipta folder kursus + state")
    i.add_argument("--courses", nargs="+", default=["BIIT3304"], help="kod kursus")
    i.set_defaults(func=cmd_init)

    d = sub.add_parser("demo", help="hantar peristiwa contoh")
    d.add_argument("--notifier", default="auto", choices=["auto", "console", "telegram"])
    d.add_argument("--course", default="BIIT3304")
    d.add_argument("--force", action="store_true", help="hantar walaupun sudah direkod")
    d.set_defaults(func=cmd_demo)

    po = sub.add_parser("poll", help="polling sumber (sample/json/live)")
    po.add_argument("--source", default="sample", choices=["sample", "json", "live"])
    po.add_argument("--file", help="fail JSON untuk --source json")
    po.add_argument("--notifier", default="auto", choices=["auto", "console", "telegram"])
    po.add_argument("--course", default="BIIT3304")
    po.add_argument("--once", action="store_true")
    po.add_argument("--interval", type=int, default=300)
    po.add_argument("--force", action="store_true")
    po.set_defaults(func=cmd_poll)

    s = sub.add_parser("status", help="tunjuk state dan folder kursus")
    s.set_defaults(func=cmd_status)

    r = sub.add_parser("reset-state", help="kosongkan rekod notifikasi")
    r.add_argument("--yes", action="store_true")
    r.set_defaults(func=cmd_reset)

    t = sub.add_parser("test-telegram", help="hantar mesej ujian ke Telegram")
    t.set_defaults(func=cmd_test_telegram)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings(args.env)
    setup_logging(settings.log_level)
    return args.func(args, settings)


if __name__ == "__main__":
    raise SystemExit(main())
