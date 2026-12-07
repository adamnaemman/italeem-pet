"""Kilang notifier: pilih konsol atau Telegram berdasarkan konfigurasi."""

from __future__ import annotations

import logging

from app.config import Settings
from app.notifier.base import Notifier
from app.notifier.console import ConsoleNotifier
from app.notifier.telegram import TelegramNotifier

log = logging.getLogger(__name__)

__all__ = ["Notifier", "ConsoleNotifier", "TelegramNotifier", "build_notifier"]


def build_notifier(settings: Settings, choice: str = "auto") -> Notifier:
    """choice: 'auto' | 'console' | 'telegram'."""
    choice = (choice or "auto").lower()
    if choice == "console":
        return ConsoleNotifier()
    if choice == "telegram":
        return TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
    if settings.telegram_enabled:
        return TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
    log.info("Token Telegram tiada — guna ConsoleNotifier (demo lokal).")
    return ConsoleNotifier()
