#!/usr/bin/env python3
"""Urus override due date peribadi (M5a).

    python tools/override.py list
    python tools/override.py set --course "BICS 4343_02 SEM1" --name "Lab 4: Autoencoder and Simple GAN on Handwritten Digits is due" --my-due 2026-12-10T22:00:00+08:00 --note "siap awal"
    python tools/override.py remove --course "..." --name "..."
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app import italeem_overrides as ov  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Override due date peribadi iTa'LeEm")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="senarai override")

    s = sub.add_parser("set", help="tetapkan due peribadi")
    s.add_argument("--course", required=True)
    s.add_argument("--name", required=True)
    s.add_argument("--my-due", required=True, help="ISO, cth 2026-12-10T22:00:00+08:00")
    s.add_argument("--note", default="")

    r = sub.add_parser("remove", help="buang override")
    r.add_argument("--course", required=True)
    r.add_argument("--name", required=True)

    args = ap.parse_args()

    if args.cmd == "list":
        data = ov.load()
        if not data["items"]:
            print("(tiada override)")
            return 0
        for k, v in data["items"].items():
            print(f"{k}  ->  {v['my_due']}  {v.get('note', '')}")
        return 0

    if args.cmd == "set":
        entry = ov.set_override(args.course, args.name, args.my_due, args.note)
        print(json.dumps({"ok": True, **entry}, ensure_ascii=False))
        return 0

    ok = ov.remove(args.course, args.name)
    print(json.dumps({"ok": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
