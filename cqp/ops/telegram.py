"""Minimal Telegram Bot API client (sendMessage, sendDocument, getUpdates). No third-party SDK."""
from __future__ import annotations

import requests

API = "https://api.telegram.org/bot{token}/{method}"
LIMIT = 3900


def _chunks(text: str):
    while text:
        if len(text) <= LIMIT:
            yield text
            return
        cut = text.rfind("\n", 0, LIMIT)
        cut = cut if cut > 1000 else LIMIT
        yield text[:cut]
        text = text[cut:].lstrip("\n")


class Telegram:
    def __init__(self, token: str, chat_id: str | int, timeout: float = 30):
        self.token, self.chat_id, self.timeout = token, str(chat_id), timeout

    def _call(self, method: str, **kw):
        r = requests.post(API.format(token=self.token, method=method), timeout=self.timeout, **kw)
        r.raise_for_status()
        return r.json()

    def send(self, text: str) -> None:
        for part in _chunks(text):
            self._call("sendMessage", data={"chat_id": self.chat_id, "text": part, "disable_web_page_preview": True})

    def send_document(self, filename: str, content: bytes, caption: str = "") -> None:
        self._call("sendDocument", data={"chat_id": self.chat_id, "caption": caption[:1000]},
                   files={"document": (filename, content)})

    def updates(self, offset: int | None, timeout: int = 50) -> list[dict]:
        r = requests.get(API.format(token=self.token, method="getUpdates"),
                         params={"offset": offset, "timeout": timeout, "allowed_updates": '["message"]'},
                         timeout=timeout + 15)
        r.raise_for_status()
        return r.json().get("result", [])
