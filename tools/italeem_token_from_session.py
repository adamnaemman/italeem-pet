#!/usr/bin/env python3
"""Tukar sesi browser (MoodleSession) kepada wstoken Moodle — laluan rasmi app mudah alih.

Kenapa perlu: akaun kau guna CAS + MFA, jadi /login/token.php tak boleh authenticate.
Tetapi Moodle menyediakan `admin/tool/mobile/launch.php`: bila kau SUDAH log masuk,
endpoint itu mengeluarkan token web service yang sah untuk app Moodle Mobile.
Kita tiru langkah yang sama — bukan bypass, sekadar menukar sesi kau sendiri kepada token.

Prasyarat: ITALEEM_COOKIE dalam .env (guna tools/chrome_cookie.py --save)

Guna:
    python tools/italeem_token_from_session.py
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import sys
from pathlib import Path
from urllib.parse import unquote

import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

BASE = os.getenv("ITALEEM_BASE", "https://italeemc.iium.edu.my").rstrip("/")
SERVICE = os.getenv("ITALEEM_SERVICE", "moodle_mobile_app")
SCHEME = os.getenv("ITALEEM_URLSCHEME", "moodlex")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def cookie_pairs() -> dict[str, str]:
    raw = os.getenv("ITALEEM_COOKIE", "").strip().strip('"')
    if not raw:
        sys.exit("ITALEEM_COOKIE kosong — jalankan tools/chrome_cookie.py --save dahulu")
    if "=" not in raw:
        return {"MoodleSession": raw}
    pairs = {}
    for chunk in raw.split(";"):
        chunk = chunk.strip()
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            pairs[k.strip()] = v.strip()
    return pairs


def build_session() -> requests.Session:
    """Masukkan cookie ke dalam cookie jar (bukan header mentah) supaya Moodle boleh
    menggilirkan sesi tanpa mematahkan permintaan seterusnya."""
    host = BASE.split("://", 1)[1].split("/", 1)[0]
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    for name, value in cookie_pairs().items():
        s.cookies.set_cookie(requests.cookies.create_cookie(
            domain=host, path="/", name=name, value=value, secure=True))
    return s


def write_env(pairs: dict[str, str]) -> Path:
    env_path = PROJECT_ROOT / ".env"
    lines = []
    if env_path.exists():
        keys = set(pairs)
        lines = [ln for ln in env_path.read_text(encoding="utf-8").splitlines()
                 if ln.split("=")[0].strip() not in keys]
    lines += [f"{k}={v}" for k, v in pairs.items()]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


def main() -> int:
    passport = secrets.token_hex(16)
    url = f"{BASE}/admin/tool/mobile/launch.php"
    params = {"service": SERVICE, "passport": passport, "urlscheme": SCHEME, "confirmed": "1"}

    s = build_session()
    r = s.get(url, params=params, allow_redirects=False, timeout=30)
    location = r.headers.get("location", "")

    print(f"HTTP {r.status_code} -> {location[:120] or '(tiada location)'}")

    if "/login/index.php" in location:
        print("Sesi tamat: cookie tidak sah lagi. Login semula, kemudian jalankan "
              "tools/chrome_cookie.py --save")
        return 1
    if f"{SCHEME}://" in location:
        payload = location.split("token=", 1)[1]
    else:
        # Moodle 5.x memulangkan halaman HTML dengan pautan token= di dalamnya
        m = re.search(r"token=([A-Za-z0-9%+/=]+)", r.text)
        if not m:
            print("Endpoint tidak mengeluarkan token. Service mudah alih mungkin dimatikan.")
            return 1
        payload = m.group(1)
    raw = base64.b64decode(unquote(payload)).decode("utf-8", "replace")
    parts = raw.split(":::")
    if len(parts) < 2:
        print("Format payload tidak dijangka:", raw[:120])
        return 1

    signature, token = parts[0], parts[1]
    privatetoken = parts[2] if len(parts) > 2 else ""
    if len(token) < 20:  # susunan lain: token di hujung
        token, signature = parts[-1], parts[0]
    expected = hashlib.sha1((BASE + passport).encode("utf-8")).hexdigest()
    print("tandatangan sah:", signature == expected)
    print(f"TOKEN: {token[:6]}…{token[-4:]} (panjang {len(token)})")

    info = s.post(f"{BASE}/webservice/rest/server.php",
                  data={"wstoken": token, "wsfunction": "core_webservice_get_site_info",
                        "moodlewsrestformat": "json"}, timeout=30).json()
    if isinstance(info, dict) and "sitename" in info:
        print(f"sahkan: {info['sitename']} | {info.get('fullname')} | userid {info.get('userid')}")
    else:
        print("amaran site_info:", json.dumps(info)[:200])

    pairs = {"ITALEEM_TOKEN": token}
    if privatetoken:
        pairs["ITALEEM_PRIVATE_TOKEN"] = privatetoken
    print("disimpan:", write_env(pairs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
