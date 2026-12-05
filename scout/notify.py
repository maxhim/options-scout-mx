"""Telegram delivery (optional). env: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID. Text is Telegram HTML."""
from __future__ import annotations

import html
import os
import time

LIMIT = 4000
LINK = {"ru": "Полный бриф", "en": "Full brief", "uk": "Повний бриф (англ.)"}


def _fit(text: str) -> str:
    """Cut on line boundaries so HTML tags are never split."""
    if len(text) <= LIMIT:
        return text
    out, n = [], 0
    for line in text.split("\n"):
        if n + len(line) + 1 > LIMIT - 40:
            out.append("…")
            break
        out.append(line)
        n += len(line) + 1
    return "\n".join(out)


RETRY_WAIT = (2, 5, 10)


def _post(token, chat, text, waits=RETRY_WAIT):
    """Send one message. Network errors and Telegram 5xx/429 are retried; never raises,
    so one failed chat can't stop the run before the journal and the site are saved."""
    import requests

    for i in range(len(waits) + 1):
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              json={"chat_id": chat, "text": _fit(text), "parse_mode": "HTML",
                                    "disable_web_page_preview": True}, timeout=20)
            if r.ok:
                return True
            if r.status_code < 500 and r.status_code != 429:  # blocked bot, bad chat: retrying won't help
                print(f"telegram {chat}: HTTP {r.status_code}")
                return False
            err = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            err = type(e).__name__
        if i < len(waits):
            time.sleep(waits[i])
    print(f"telegram {chat}: not delivered ({err})")
    return False


def with_link(text: str, url: str | None, lang: str = "ru") -> str:
    if not url:
        return text
    return text + f'\n\n🔗 <a href="{html.escape(url, quote=True)}">{LINK[lang]}</a>'


def site_url(lang: str) -> str | None:
    base = os.environ.get("SCOUT_REPORT_URL")
    if not base:
        return None
    return base.rstrip("/") + ("/en/" if lang in ("en", "uk") else "/")   # no Ukrainian site: English


def telegram(text: str, url: str | None = None, lang: str = "ru") -> bool:
    """Owner only (test runs, service messages)."""
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    return _post(token, chat, with_link(text, url, lang) if url else text)


def broadcast(texts: dict[str, str], recipients: dict[str, str], extra: dict[str, str] | None = None) -> int:
    """texts: lang -> message; recipients: chat_id -> lang; extra: chat_id -> a line added for that chat only.
    Returns messages delivered."""
    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        return 0
    sent = 0
    for chat, lang in recipients.items():
        text = texts.get(lang) or texts.get("ru")
        if not text:
            continue
        if extra and extra.get(chat):
            text = text + "\n\n" + extra[chat]
        sent += bool(_post(token, chat, with_link(text, site_url(lang), lang)))
        time.sleep(0.05)  # well under Telegram's 30 messages/second
    if recipients and not sent:
        owner = os.environ.get("TELEGRAM_CHAT_ID")
        if owner:
            _post(token, owner, "⚠️ Рассылка не доставлена: Telegram недоступен. Журнал и сайт сохранены.")
    return sent
