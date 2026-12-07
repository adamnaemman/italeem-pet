#!/usr/bin/env python3
"""Buka tetingkap Chrome khas untuk iTa'LeEm + port debug (CDP).

Kenapa cara ini: MoodleSession ialah *session cookie* — ia dimusnahkan bila browser
ditutup, jadi membaca fail cookie Chrome tak boleh dipercayai. Penyelesaian: buka satu
tetingkap Chrome yang kekal terbuka, kau login di situ (CAS + MFA), dan aku baca cookie
melalui DevTools Protocol tanpa menyentuh fail atau meminta password.

Guna:
    python tools/italeem_login_window.py        # buka tetingkap login
    # ... log masuk (MFA) dalam tetingkap itu ...
    python tools/italeem_cookie_from_cdp.py     # ambil cookie + tukar jadi token
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import requests

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROFILE = PROJECT_ROOT / ".chrome-italeem"
PORT = 9333  # elak 9222 (digunakan daemon browser lain di mesin ini)
URL = "https://italeemc.iium.edu.my/login/index.php"


def active_port() -> int | None:
    """Chrome menulis port DevTools sebenar dalam profil (boleh berubah jika port sibuk)."""
    f = PROFILE / "DevToolsActivePort"
    if f.exists():
        try:
            return int(f.read_text(encoding="utf-8").splitlines()[0].strip())
        except (ValueError, IndexError):
            return None
    return None


def cdp_ready(timeout: float = 25.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        port = active_port() or PORT
        try:
            r = requests.get(f"http://127.0.0.1:{port}/json/version", timeout=2)
            if r.ok and "webSocketDebuggerUrl" in r.text:
                return True
        except requests.RequestException:
            pass
        time.sleep(1)
    return False


def main() -> int:
    if cdp_ready(1.0):
        print(f"Chrome debug sudah berjalan di port {PORT} — teruskan login dalam tetingkap itu.")
        return 0
    if not Path(CHROME).exists():
        print(f"Chrome tidak dijumpai di {CHROME}", file=sys.stderr)
        return 2

    PROFILE.mkdir(parents=True, exist_ok=True)
    args = [
        CHROME,
        f"--remote-debugging-port={PORT}",
        f"--user-data-dir={PROFILE}",
        "--no-first-run",
        "--no-default-browser-check",
        "--new-window",
        URL,
    ]
    subprocess.Popen(args, close_fds=True)
    if not cdp_ready():
        print("Chrome dibuka tetapi port debug tidak menyahut.", file=sys.stderr)
        return 1
    print(f"Chrome dibuka (profil: {PROFILE.name}).")
    print("1) Log masuk iTa'LeEm dalam tetingkap itu (CAS + MFA).")
    print("2) Biarkan tetingkap terbuka.")
    print("3) Jalankan: python tools/italeem_cookie_from_cdp.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
