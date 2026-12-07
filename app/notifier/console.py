"""Notifier konsol — untuk demo tanpa token Telegram."""

from __future__ import annotations

import re

from app.notifier.base import Notifier

_TAG = re.compile(r"<[^>]+>")


class ConsoleNotifier(Notifier):
    name = "console"

    def __init__(self, stream=None) -> None:
        self.stream = stream
        self.sent: list[str] = []

    def send_text(self, text: str) -> bool:
        plain = _TAG.sub("", text)
        self.sent.append(text)
        print("-" * 60)
        print(plain)
        print("-" * 60)
        return True
