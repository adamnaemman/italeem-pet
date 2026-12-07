#!/usr/bin/env python3
"""Ambil MoodleSession dari tetingkap Chrome CDP, simpan ke .env, dan tukar jadi token.

Prasyarat: `python tools/italeem_login_window.py` dan kau sudah log masuk dalam tetingkap itu.

Guna:
    python tools/italeem_cookie_from_cdp.py            # simpan cookie sahaja
    python tools/italeem_cookie_from_cdp.py --token    # simpan cookie + tukar jadi wstoken
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import requests
import websocket

PORT = 9333
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def active_port() -> int:
    f = PROJECT_ROOT / ".chrome-italeem" / "DevToolsActivePort"
    if f.exists():
        try:
            return int(f.read_text(encoding="utf-8").splitlines()[0].strip())
        except (ValueError, IndexError):
            pass
    return PORT


def page_target() -> dict:
    port = active_port()
    try:
        targets = requests.get(f"http://127.0.0.1:{port}/json/list", timeout=5).json()
    except ValueError:
        sys.exit(f"Port debug {port} tidak menyahut JSON. Jalankan tools/italeem_login_window.py dahulu.")
    pages = [t for t in targets if t.get("type") == "page" and "iium" in t.get("url", "")]
    if not pages:
        pages = [t for t in targets if t.get("type") == "page"]
    if not pages:
        sys.exit("Tiada tab aktif dalam Chrome debug. Jalankan tools/italeem_login_window.py dahulu.")
    return pages[0]


class CDP:
    def __init__(self, ws_url: str) -> None:
        self.ws = websocket.create_connection(ws_url, timeout=20)
        self.id = 0

    def call(self, method: str, **params):
        self.id += 1
        self.ws.send(json.dumps({"id": self.id, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.id:
                return msg

    def close(self) -> None:
        try:
            self.ws.close()
        except Exception:
            pass


def save_env(key: str, value: str) -> Path:
    env_path = PROJECT_ROOT / ".env"
    lines = []
    if env_path.exists():
        lines = [ln for ln in env_path.read_text(encoding="utf-8").splitlines()
                 if not ln.split("=")[0].strip() == key]
    lines.append(f"{key}={value}")
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", action="store_true", help="terus tukar cookie jadi wstoken")
    args = ap.parse_args()

    target = page_target()
    print("tab:", target.get("url", "")[:90])
    cdp = CDP(target["webSocketDebuggerUrl"])
    try:
        res = cdp.call("Network.getCookies", urls=["https://italeemc.iium.edu.my/"])
    finally:
        cdp.close()

    cookies = (res.get("result") or {}).get("cookies", [])
    iium = [c for c in cookies if "iium" in c.get("domain", "")]
    if not iium:
        print("Tiada cookie iium — kau belum log masuk dalam tetingkap Chrome tu?")
        return 1

    header = "; ".join(f"{c['name']}={c['value']}" for c in iium)
    for c in iium:
        v = c["value"]
        print(f"  {c['name']} = {v[:6]}…{v[-4:]} (panjang {len(v)})")
    print("disimpan:", save_env("ITALEEM_COOKIE", header))

    if args.token:
        print("\n>> tukar kepada token …")
        return subprocess.call([sys.executable, str(PROJECT_ROOT / "tools" / "italeem_token_from_session.py")])
    return 0


if __name__ == "__main__":
    sys.exit(main())
