#!/usr/bin/env python3
"""Dapatkan token web service Moodle (iTa'LeEm) — password tidak pernah dipaparkan.

Cara guna (jalankan SENDIRI dalam terminal, jangan taip password dalam chat):

    python tools/italeem_token.py --username 2418711
    # password diminta secara tersembunyi (getpass), tidak masuk history shell

Skrip akan:
  1. POST ke /login/token.php dengan service=moodle_mobile_app
  2. Sahkan token dengan core_webservice_get_site_info
  3. Tulis ITALEEM_TOKEN=... ke dalam .env projek (jika berjaya)
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

import requests

BASE = os.getenv("ITALEEM_BASE", "https://italeemc.iium.edu.my")
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def mint_token(username: str, password: str) -> dict:
    resp = requests.post(
        f"{BASE}/login/token.php",
        data={"username": username, "password": password, "service": "moodle_mobile_app"},
        timeout=30,
        headers={"User-Agent": "Mozilla/5.0 (PoC iTa'LeEm monitor)"},
    )
    try:
        return resp.json()
    except json.JSONDecodeError:
        return {"error": f"balasan bukan JSON (HTTP {resp.status_code})", "raw": resp.text[:200]}


def call_ws(token: str, function: str, **params) -> dict:
    payload = {
        "wstoken": token,
        "wsfunction": function,
        "moodlewsrestformat": "json",
        **{k: v for k, v in params.items()},
    }
    resp = requests.post(f"{BASE}/webservice/rest/server.php", data=payload, timeout=30)
    try:
        return resp.json()
    except json.JSONDecodeError:
        return {"error": f"bukan JSON (HTTP {resp.status_code})", "raw": resp.text[:200]}


def write_env(key: str, value: str) -> Path:
    env_path = PROJECT_ROOT / ".env"
    lines = []
    if env_path.exists():
        lines = [ln for ln in env_path.read_text(encoding="utf-8").splitlines()
                 if not ln.strip().startswith(f"{key}=")]
    lines.append(f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


def main() -> int:
    ap = argparse.ArgumentParser(description="Dapatkan token web service iTa'LeEm (Moodle)")
    ap.add_argument("--username", required=True, help="username iTa'LeEm (contoh: matric)")
    ap.add_argument("--service", default="moodle_mobile_app")
    ap.add_argument("--no-save", action="store_true", help="jangan tulis ke .env")
    args = ap.parse_args()

    password = getpass.getpass("Password iTa'LeEm (tidak akan dipaparkan): ")
    result = mint_token(args.username, password)
    del password

    if "token" not in result:
        print("GAGAL mint token.")
        print(json.dumps(result, indent=2)[:800])
        print("\nKemungkinan punca:")
        print("  - service moodle_mobile_app tidak di-enable untuk pelajar")
        print("  - akaun guna SSO sahaja (Google/Microsoft) — token.php tak terima")
        print("  - username sepatutnya matric tanpa @")
        return 1

    token = result["token"]
    print(f"TOKEN OK: {token[:6]}…{token[-4:]} (panjang {len(token)})")

    info = call_ws(token, "core_webservice_get_site_info")
    if isinstance(info, dict) and "sitename" in info:
        print(f"sahkan: {info.get('sitename')} | user: {info.get('fullname')} | release {info.get('release')}")
    else:
        print("amaran: site_info gagal:", json.dumps(info)[:300])

    if not args.no_save:
        p = write_env("ITALEEM_TOKEN", token)
        print(f"disimpan dalam {p} (jangan commit fail ni)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
