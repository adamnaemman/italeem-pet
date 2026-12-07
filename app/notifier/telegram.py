"""Notifier Telegram berasaskan pyTelegramBotAPI (telebot).

Token TIDAK pernah ditulis dalam kod — ia datang dari .env / environment.
"""

from __future__ import annotations

import logging
import time

from app.notifier.base import Notifier

log = logging.getLogger(__name__)


class TelegramNotifier(Notifier):
    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str, *, retries: int = 3,
                 parse_mode: str = "HTML", bot=None) -> None:
        if not bot_token:
            raise ValueError("TELEGRAM_BOT_TOKEN kosong — isi dalam .env")
        if not chat_id:
            raise ValueError("TELEGRAM_CHAT_ID kosong — isi dalam .env")
        self.chat_id = str(chat_id)
        self.retries = retries
        self.parse_mode = parse_mode
        if bot is None:
            import telebot  # import lambat supaya CLI demo tak perlu telebot
            bot = telebot.TeleBot(bot_token, parse_mode=parse_mode)
        self.bot = bot

    def send_text(self, text: str) -> bool:
        for attempt in range(1, self.retries + 1):
            try:
                self.bot.send_message(
                    self.chat_id,
                    text,
                    parse_mode=self.parse_mode,
                    disable_web_page_preview=True,
                )
                return True
            except Exception as exc:  # rangkaian / token / rate limit
                log.warning("hantar Telegram gagal (cubaan %s/%s): %s", attempt, self.retries, exc)
                if attempt < self.retries:
                    time.sleep(2 * attempt)
        return False
