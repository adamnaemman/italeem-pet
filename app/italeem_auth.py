"""Kesihatan kredensial iTa'LeEm: token (API) vs cookie (HTML attendance).

Kenapa berasingan: keupayaan berbeza bergantung pada kredensial berbeza.
- token  -> courses, files, assignments, submissions, deadlines, announcements
- cookie -> attendance (modul attendance tiada dalam senarai fungsi web service)

Tool lain memanggil `check()` di permulaan supaya kegagalan dilaporkan sebagai
"degraded: attendance (cookie tamat)" dan bukan kegagalan keseluruhan.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field, asdict

import requests

from app import italeem_client as ic
from app.italeem_errors import ItaleemCookieError, ItaleemNetworkError, ItaleemTokenError

CACHE_KEY = "auth:state"
CACHE_TTL = 120


@dataclass
class AuthState:
    token_valid: bool = False
    token_reason: str = ""
    userid: int | None = None
    user: str | None = None
    cookie_present: bool = False
    cookie_valid: bool = False
    cookie_reason: str = ""
    checked_at: str = ""
    features: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _check_token(state: AuthState) -> None:
    try:
        info = ic.ws("core_webservice_get_site_info", _refresh=True, _ttl=0)
        state.token_valid = True
        state.userid = info.get("userid")
        state.user = info.get("fullname")
    except ItaleemTokenError as exc:
        state.token_reason = str(exc)
    except ItaleemNetworkError as exc:
        state.token_reason = f"rangkaian: {exc}"
    except Exception as exc:  # noqa: BLE001
        state.token_reason = f"{type(exc).__name__}: {exc}"


def _check_cookie(state: AuthState) -> None:
    raw = os.getenv("ITALEEM_COOKIE", "").strip()
    state.cookie_present = bool(raw)
    if not raw:
        state.cookie_reason = "ITALEEM_COOKIE kosong"
        return
    try:
        sess = ic._session()  # noqa: SLF001 - satu-satunya pembina sesi
        r = sess.get(f"{ic.BASE}/my/courses.php", timeout=30, allow_redirects=True)
        if "login/index.php" in r.url:
            state.cookie_reason = "sesi tamat (redirect ke login)"
            return
        if "Cookies must be enabled" in r.text:
            state.cookie_reason = "cookie ditolak oleh Moodle"
            return
        state.cookie_valid = True
    except ItaleemCookieError as exc:
        state.cookie_reason = str(exc)
    except requests.RequestException as exc:
        state.cookie_reason = f"rangkaian: {exc}"


def check(refresh: bool = False) -> AuthState:
    if not refresh:
        hit = ic.cache().get(CACHE_KEY)
        if hit:
            return AuthState(**hit)

    state = AuthState(checked_at=_now())
    _check_token(state)
    _check_cookie(state)

    state.features = {
        "status": "ok" if state.token_valid else "down (token)",
        "courses": "ok" if state.token_valid else "down (token)",
        "assignments": "ok" if state.token_valid else "down (token)",
        "changes": "ok" if state.token_valid else "down (token)",
        "submissions": "ok" if state.token_valid else "down (token)",
        "deadlines": "ok" if state.token_valid else "down (token)",
        "announcements": "ok" if state.token_valid else "down (token)",
        "files": "ok" if state.token_valid else "down (token)",
        "attendance": "ok" if (state.token_valid and state.cookie_valid)
        else ("degraded (cookie)" if state.token_valid else "down (token)"),
    }

    ic.cache().set(CACHE_KEY, state.as_dict(), CACHE_TTL)
    return state


def require_token() -> AuthState:
    state = check()
    if not state.token_valid:
        raise ItaleemTokenError(
            f"token tidak sah: {state.token_reason}. Jalankan tools/italeem_token_from_session.py"
        )
    return state
