#!/usr/bin/env python3
"""Sahkan / uji cookie sesi iTa'LeEm (jalan B, bila token web service tak dibenarkan).

Cara dapatkan cookie (2 minit):
  1. Buka https://italeemc.iium.edu.my dan log masuk seperti biasa
  2. Tekan F12 -> tab Application -> Cookies -> https://italeemc.iium.edu.my
  3. Cari baris bernama `MoodleSession`, copy nilainya
  4. Simpan ke .env:  ITALEEM_COOKIE=MoodleSession=<nilai>

Skrip ini hanya MEMBACA halaman awam/milik akaun kau — tiada POST, tiada ubah data.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

BASE = os.getenv("ITALEEM_BASE", "https://italeemc.iium.edu.my")


def normalise(raw: str) -> str:
    """Terima sama ada nilai MoodleSession sahaja atau header cookie penuh."""
    raw = raw.strip().strip('"')
    if not raw:
        return raw
    if "=" in raw and (";" in raw or raw.lower().startswith("moodlesession=")):
        return raw  # header penuh, guna seperti diberi
    return f"MoodleSession={raw}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Uji cookie sesi iTa'LeEm")
    ap.add_argument("--cookie", help="nilai MoodleSession atau header cookie penuh")
    ap.add_argument("--user-agent", help="User-Agent yang sama dengan browser kau (jika sesi diikat)")
    args = ap.parse_args()

    raw = args.cookie or os.getenv("ITALEEM_COOKIE", "")
    if not raw:
        print("Tiada cookie. Set ITALEEM_COOKIE dalam .env atau guna --cookie", file=sys.stderr)
        return 2

    host = BASE.split("://", 1)[1].split("/", 1)[0]
    sess = requests.Session()
    sess.headers.update({
        "User-Agent": args.user_agent or os.getenv("ITALEEM_USER_AGENT")
        or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    })
    for chunk in normalise(raw).split(";"):
        chunk = chunk.strip()
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            sess.cookies.set_cookie(requests.cookies.create_cookie(
                domain=host, path="/", name=k.strip(), value=v.strip(), secure=True))

    dashboard = sess.get(f"{BASE}/my/courses.php", timeout=30, allow_redirects=True)
    logged_in = "login/index.php" not in dashboard.url
    if "Cookies must be enabled" in dashboard.text:
        print("Moodle menolak sesi: cookie tidak diterima atau sudah tamat.")
        logged_in = False

    print(f"HTTP {dashboard.status_code} -> {dashboard.url}")
    print("status:", "LOG MASUK OK" if logged_in else "COOKIE TAMAT / TIDAK SAH")

    if logged_in:
        titles = re.findall(r'class="coursename"[^>]*>\s*<a[^>]*>([^<]+)</a>', dashboard.text)
        if not titles:
            titles = re.findall(r'<h3[^>]*class="[^"]*course[^"]*"[^>]*>\s*([^<]{3,80})\s*</h3>', dashboard.text)
        print(f"kursus dikesan: {len(titles)}")
        for t in titles[:10]:
            print("  -", re.sub(r"\s+", " ", t).strip())
        if not titles:
            print("(HTML mungkin berbeza — hantar satu halaman /my/courses.php untuk aku laraskan parser)")
    return 0 if logged_in else 1


if __name__ == "__main__":
    sys.exit(main())
