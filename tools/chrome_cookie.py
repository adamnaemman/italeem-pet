#!/usr/bin/env python3
"""Ambil cookie MoodleSession terus dari profil Chrome — tiada copy-paste F12.

Cara guna:
    python tools/chrome_cookie.py --domain iium.edu.my --name MoodleSession --save

Ia membaca (baca sahaja) fail cookie Chrome, menyahsulit guna kunci DPAPI milik
akaun Windows kau sendiri, dan (dengan --save) menulis ITALEEM_COOKIE ke .env.
Nilai cookie tidak pernah dipaparkan penuh — hanya topeng.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

try:
    import win32crypt  # pywin32
except ImportError:  # pragma: no cover
    sys.exit("pywin32 tiada: pip install pywin32")

try:
    from Crypto.Cipher import AES  # pycryptodome
except ImportError:  # pragma: no cover
    sys.exit("pycryptodome tiada: pip install pycryptodome")

CHROME_ROOT = Path(os.environ["LOCALAPPDATA"]) / "Google" / "Chrome" / "User Data"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def chrome_key() -> bytes:
    state = json.loads((CHROME_ROOT / "Local State").read_text(encoding="utf-8"))
    enc = base64.b64decode(state["os_crypt"]["encrypted_key"])
    assert enc.startswith(b"DPAPI"), "kunci bukan format DPAPI"
    return win32crypt.CryptUnprotectData(enc[5:], None, None, None, 0)[1]


def decrypt_value(key: bytes, blob: bytes) -> str:
    if blob[:3] in (b"v10", b"v11"):
        nonce, payload = blob[3:15], blob[15:]
        cipher = AES.new(key, AES.MODE_GCM, nonce=nonce)
        return cipher.decrypt_and_verify(payload[:-16], payload[-16:]).decode("utf-8", "replace")
    # fallback lama (DPAPI terus)
    return win32crypt.CryptUnprotectData(blob, None, None, None, 0)[1].decode("utf-8", "replace")


def copy_locked(db: Path, dest: Path, wait_seconds: int = 0) -> bool:
    """Salin DB cookie; kalau Chrome mengunci fail, tunggu sampai kau tutup Chrome."""
    deadline = time.time() + max(wait_seconds, 0)
    first = True
    while True:
        try:
            shutil.copy2(db, dest)
            return True
        except PermissionError:
            if time.time() >= deadline:
                return False
            if first:
                print(f"Chrome sedang mengunci {db.name}. Tutup Chrome (atau tutup tab sahaja tak cukup) — "
                      f"menunggu sehingga {wait_seconds}s…")
                first = False
            time.sleep(2)


def find_cookies(domain_filter: str, name_filter: str | None, wait_seconds: int = 0) -> list[dict]:
    key = chrome_key()
    found: list[dict] = []
    for profile in sorted(CHROME_ROOT.glob("*")):
        db = profile / "Network" / "Cookies"
        if not db.exists():
            db = profile / "Cookies"
        if not db.exists():
            continue
        tmp = Path(tempfile.mkdtemp()) / "cookies.db"
        if not copy_locked(db, tmp, wait_seconds):
            print(f"(langkau {profile.name}: fail dikunci Chrome)")
            continue
        try:
            con = sqlite3.connect(f"file:{tmp}?mode=ro", uri=True)
            rows = con.execute(
                "SELECT host_key, name, encrypted_value, expires_utc FROM cookies "
                "WHERE host_key LIKE ?" + (" AND name = ?" if name_filter else ""),
                (f"%{domain_filter}%",) + ((name_filter,) if name_filter else ()),
            ).fetchall()
            con.close()
        except Exception as exc:  # DB dikunci / format lain
            print(f"(langkau {profile.name}: {exc})")
            continue
        for host, name, enc, exp in rows:
            try:
                value = decrypt_value(key, enc)
            except Exception:
                continue
            found.append({"profile": profile.name, "host": host, "name": name,
                          "value": value, "expires_utc": exp})
    return found


def mask(value: str) -> str:
    if len(value) <= 12:
        return value[:2] + "…"
    return f"{value[:6]}…{value[-4:]} (panjang {len(value)})"


def save_env(key: str, value: str) -> Path:
    env_path = PROJECT_ROOT / ".env"
    lines = []
    if env_path.exists():
        lines = [ln for ln in env_path.read_text(encoding="utf-8").splitlines()
                 if not ln.strip().startswith(f"{key}=")]
    lines.append(f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


def main() -> int:
    ap = argparse.ArgumentParser(description="Ambil cookie Chrome untuk domain tertentu")
    ap.add_argument("--domain", default="iium.edu.my")
    ap.add_argument("--name", default="MoodleSession")
    ap.add_argument("--save", action="store_true", help="tulis ITALEEM_COOKIE ke .env")
    ap.add_argument("--list", action="store_true", help="senaraikan semua cookie domain tanpa tapisan nama")
    ap.add_argument("--wait", type=int, default=120, help="tunggu Chrome ditutup sehingga N saat")
    args = ap.parse_args()

    if not CHROME_ROOT.exists():
        print(f"Profil Chrome tidak dijumpai di {CHROME_ROOT}", file=sys.stderr)
        return 2

    cookies = find_cookies(args.domain, None if args.list else args.name, wait_seconds=args.wait)
    if not cookies:
        print(f"Tiada cookie '{args.name}' untuk domain {args.domain}.")
        print("Pastikan kau sudah log masuk iTa'LeEm dalam Chrome (profil yang sama).")
        return 1

    for c in cookies:
        print(f"[{c['profile']}] {c['host']} :: {c['name']} = {mask(c['value'])}")

    target = cookies[0]
    if args.save:
        header = "; ".join(f"{c['name']}={c['value']}" for c in cookies)
        p = save_env("ITALEEM_COOKIE", header)
        print(f"disimpan {len(cookies)} cookie ke {p}: " + ", ".join(c["name"] for c in cookies))
    return 0


if __name__ == "__main__":
    sys.exit(main())
