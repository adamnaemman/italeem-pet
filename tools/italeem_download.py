#!/usr/bin/env python3
"""Muat turun fail iTa'LeEm ke folder akademik sedia ada (ikut data/state/filemap.json).

Selamat:
  - tidak menimpa fail sedia ada yang sama saiz (dikira 'skip')
  - tiada pemadaman
  - tulis ke .part dahulu, kemudian rename
  - rekod ke data/state/download-log.json

Guna:
    python tools/italeem_download.py --dry-run
    python tools/italeem_download.py --run [--workers 4]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(PROJECT_ROOT / ".env")

MAP = PROJECT_ROOT / "data" / "state" / "filemap.json"
LOG = PROJECT_ROOT / "data" / "state" / "download-log.json"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def sane(path: Path) -> Path:
    """Pendekkan laluan Windows yang terlalu panjang."""
    s = str(path)
    if len(s) <= 250:
        return path
    stem, suffix = path.stem[:80], path.suffix[:10]
    return path.with_name(f"{stem}{suffix}")


def _timeout_for(expected: int) -> tuple[float, float]:
    """Fail besar dapat masa menunggu lebih panjang (saiz/200KB sesaat, minimum 60s)."""
    wait = max(60.0, expected / 200_000)
    return (30.0, min(wait, 900.0))


def fetch(row: dict, token: str, attempts: int = 3) -> dict:
    url = row.get("url")
    target = sane(Path(row["target"]))
    expected = int(row.get("size") or 0)

    if not url:
        return {"target": str(target), "status": "no-url"}
    if target.exists() and expected and target.stat().st_size == expected:
        return {"target": str(target), "status": "skip", "bytes": expected}

    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    last_error = ""
    for attempt in range(1, attempts + 1):
        try:
            with requests.get(url, params={"token": token}, stream=True,
                              timeout=_timeout_for(expected), headers={"User-Agent": UA}) as r:
                if r.status_code != 200:
                    return {"target": str(target), "status": f"http-{r.status_code}"}
                written = 0
                with open(part, "wb") as fh:
                    for chunk in r.iter_content(1 << 16):
                        if chunk:
                            fh.write(chunk)
                            written += len(chunk)
            if expected and written != expected:
                part.unlink(missing_ok=True)
                last_error = f"size {written} != {expected}"
                time.sleep(2 * attempt)
                continue
            part.replace(target)
            if row.get("modified"):
                try:
                    ts = datetime.fromisoformat(row["modified"]).timestamp()
                    os.utime(target, (ts, ts))
                except ValueError:
                    pass
            return {"target": str(target), "status": "ok", "bytes": written,
                    "attempt": attempt}
        except Exception as exc:  # noqa: BLE001
            last_error = str(exc)[:140]
            part.unlink(missing_ok=True)
            time.sleep(3 * attempt)
    return {"target": str(target), "status": "error", "error": last_error}


def main() -> int:
    ap = argparse.ArgumentParser(description="Muat turun fail iTa'LeEm ke folder lokal")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    rows = json.loads(MAP.read_text(encoding="utf-8"))
    # satu fail Moodle kadang muncul dalam dua seksyen -> sasaran sama; buang pendua
    # supaya dua worker tidak menulis .part yang sama serentak
    seen_targets: set[str] = set()
    todo: list[dict] = []
    for r in rows:
        if not r.get("target") or not r.get("downloadable", True):
            continue
        if r["target"] in seen_targets:
            continue
        seen_targets.add(r["target"])
        todo.append(r)
    if args.limit:
        todo = todo[: args.limit]
    print(f"fail dalam peta: {len(rows)} | akan diproses: {len(todo)}")

    if args.dry_run or not args.run:
        buckets: dict[str, int] = {}
        for r in todo:
            kind = (r.get("match") or r.get("status") or "?").split(":")[0]
            buckets[kind] = buckets.get(kind, 0) + 1
        print("taburan padanan:", buckets)
        print("contoh 5 sasaran:")
        for r in todo[:5]:
            print(f"   {r['size']:>9} B  {r['target'][-88:]}")
        return 0

    token = os.getenv("ITALEEM_TOKEN", "").strip()
    if not token:
        print("ITALEEM_TOKEN tiada dalam .env", file=sys.stderr)
        return 2

    started = time.time()
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for i, res in enumerate(pool.map(lambda r: fetch(r, token), todo), 1):
            results.append(res)
            if i % 20 == 0:
                print(f"   ... {i}/{len(todo)} selesai ({time.time() - started:.0f}s)")

    counts: dict[str, int] = {}
    total_bytes = 0
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
        total_bytes += r.get("bytes", 0) if r["status"] in ("ok", "skip") else 0

    LOG.parent.mkdir(parents=True, exist_ok=True)
    prev = []
    if LOG.exists():
        try:
            prev = json.loads(LOG.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            prev = []
    LOG.write_text(json.dumps(prev[-5000:] + [{
        "time": datetime.now().isoformat(timespec="seconds"),
        "counts": counts, "bytes": total_bytes,
        "failures": [r for r in results if r["status"] not in ("ok", "skip")],
    }], ensure_ascii=False, indent=1), encoding="utf-8")

    print(json.dumps({"counts": counts, "megabytes": round(total_bytes / 1e6, 1),
                      "seconds": round(time.time() - started)}, ensure_ascii=False))
    for r in [x for x in results if x["status"] not in ("ok", "skip")][:10]:
        print(f"   GAGAL {r['status']:<14} {r['target'][-70:]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
