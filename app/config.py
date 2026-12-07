"""Konfigurasi berpusat — semua nilai sensitif datang dari environment / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    data_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "data")
    log_level: str = "INFO"
    request_timeout: int = 15
    # Sumber data sebenar (belum disambung dalam PoC ini)
    italeem_base_url: str = ""
    imaluum_base_url: str = ""
    # Etika: PoC ini tidak pernah menghantar borang kehadiran secara automatik
    attendance_auto_submit: bool = False

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def courses_dir(self) -> Path:
        return self.data_dir / "courses"

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"


def load_settings(env_file: str | os.PathLike[str] | None = None) -> Settings:
    """Baca .env (jika ada) dan pulangkan Settings yang tidak boleh diubah."""
    env_path = Path(env_file) if env_file else PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)

    data_dir = Path(os.getenv("DATA_DIR") or PROJECT_ROOT / "data")
    if not data_dir.is_absolute():
        data_dir = (PROJECT_ROOT / data_dir).resolve()

    auto_submit = _bool(os.getenv("ATTENDANCE_AUTO_SUBMIT"), False)
    if auto_submit:
        raise ValueError(
            "ATTENDANCE_AUTO_SUBMIT mesti 'false'. PoC ini hanya menghantar makluman "
            "dan pautan untuk pengesahan manual — bukan auto-submit kehadiran."
        )

    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        data_dir=data_dir,
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        request_timeout=int(os.getenv("REQUEST_TIMEOUT", "15")),
        italeem_base_url=os.getenv("ITALEEM_BASE_URL", "").strip(),
        imaluum_base_url=os.getenv("IMALUUM_BASE_URL", "").strip(),
        attendance_auto_submit=False,
    )
