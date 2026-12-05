"""Telegram subscribers without a server.

The 5-minute poll (poll.yml, python -m scout poll) pulls new bot messages (getUpdates), applies /start and /stop,
answers them, and stores the list in data/subscribers.enc, encrypted with a key derived from
TELEGRAM_TOKEN, so the public repo never exposes who is subscribed. Kept per user: chat id, name, language,
and the /check count of the day; /stop deletes all of it.
The owner (TELEGRAM_CHAT_ID) always receives everything, in the language of his own /start (Russian by default).

Limitation: replies arrive within 5 minutes, not instantly; instant replies would need an always-on webhook.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
from pathlib import Path

WELCOME = {
    "ru": ("🦅 <b>StrikePick</b>: подписка оформлена.\n"
           "Бриф приходит по будням в 21:35 по Мадриду (15:35 Нью-Йорк), днём — алерты о сильных идеях. "
           "По пятницам — итоги недели.\nОтписаться: /stop\n"
           "Українська: /start uk · English: /start en\n"
           "<i>Аналитика, не инвестиционный совет. Бот хранит только твой chat id, имя и язык (в зашифрованном виде); "
           "/stop удаляет их.</i>"),
    "uk": ("🦅 <b>StrikePick</b>: підписку оформлено.\n"
           "Бриф приходить у будні о 21:35 за Мадридом (15:35 Нью-Йорк), удень — алерти про сильні ідеї. "
           "У п'ятницю — підсумки тижня.\nВідписатися: /stop\n"
           "Русский: /start ru · English: /start en\n"
           "<i>Аналітика, не інвестиційна порада. Бот зберігає лише твій chat id, ім'я та мову (у зашифрованому вигляді); "
           "/stop видаляє їх.</i>"),
    "en": ("🦅 <b>StrikePick</b>: you're subscribed.\n"
           "The brief arrives on weekdays at 3:35 pm New York time, plus intraday alerts on strong ideas "
           "and a weekly recap on Fridays.\nUnsubscribe: /stop\n"
           "Українська: /start uk · Русский: /start ru\n"
           "<i>Analytics, not investment advice. The bot keeps only your chat id, name and language (encrypted); "
           "/stop deletes them.</i>"),
}
BYE = {"ru": "Подписка отменена. Вернуться: /start", "uk": "Підписку скасовано. Повернутися: /start",
       "en": "Unsubscribed. Come back any time: /start"}


def _fernet(token: str):
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("falco-subs:" + token).encode()).digest()))


def load(path: Path, token: str) -> dict:
    if not path.exists():
        return {"offset": 0, "subs": {}}
    return json.loads(_fernet(token).decrypt(path.read_bytes()))


def save(path: Path, token: str, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_fernet(token).encrypt(json.dumps(data, sort_keys=True).encode()))


def _lang(text: str, user: dict) -> str:
    arg = text.split(maxsplit=1)[1].strip().lower() if " " in text else ""
    if arg in ("ru", "en", "uk", "ua"):
        return "uk" if arg == "ua" else arg
    code = str(user.get("language_code", ""))
    if code.startswith("uk"):
        return "uk"
    return "ru" if code.startswith(("ru", "be", "kk")) else "en"


def _who(user: dict) -> str:
    if user.get("username"):
        return "@" + user["username"]
    return " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x) or "без имени"


def sync(token: str, data: dict, send, get_updates, owner: str | None = None, other: list | None = None) -> list[str]:
    """Apply /start and /stop from new messages. Returns a short log; tells the owner who joined or left.
    Any other command goes to `other` as (chat_id, text, user) when a list is given (the 5-minute poll answers them)."""
    log, events = [], []
    updates = get_updates(data.get("offset", 0))
    for u in updates:
        data["offset"] = max(data.get("offset", 0), u["update_id"] + 1)
        msg = u.get("message") or {}
        chat, text = msg.get("chat", {}), (msg.get("text") or "").strip()
        if chat.get("type") != "private" or not text:
            continue
        if not text.startswith("/"):   # a plain message (a ticker, a button): the poll decides
            if other is not None:
                other.append((str(chat["id"]), text, msg.get("from", {})))
            continue
        cid, cmd = str(chat["id"]), text.split()[0].split("@")[0].lower()
        user = msg.get("from", {})
        if cmd == "/start":
            lang = _lang(text, user)
            new = cid not in data["subs"]
            data["subs"][cid] = {"lang": lang, "since": data["subs"].get(cid, {}).get("since") or dt.date.today().isoformat(),
                                 "who": _who(user)}
            send(cid, WELCOME[lang])
            log.append(f"+{lang}")
            if new and cid != str(owner):
                events.append(f"🆕 Новый подписчик: {_who(user)} ({lang})")
        elif cmd == "/stop" and cid in data["subs"]:
            sub = data["subs"].pop(cid)
            data.get("checks", {}).pop(cid, None)   # nothing about the user is kept after /stop
            send(cid, BYE[sub["lang"]])
            log.append("-")
            if cid != str(owner):
                events.append(f"➖ Отписался: {sub.get('who') or _who(user)}")
        elif other is not None:
            other.append((cid, text, user))
    if events and owner:
        others = len([c for c in data["subs"] if c != str(owner)])
        send(str(owner), "\n".join(events) + f"\nВсего подписчиков (кроме тебя): {others}")
    return log


def recipients(data: dict, owner: str | None) -> dict[str, str]:
    """chat_id -> language. The owner always gets the messages: in the language of his own /start, else Russian."""
    out = {cid: s["lang"] for cid, s in data.get("subs", {}).items()}
    if owner and str(owner) not in out:
        out[str(owner)] = "ru"
    return out


def poll_secret(token: str) -> str:
    """Bearer token for the bot gateway's /pending: derived from the bot token (same formula in cloudflare.yml)."""
    return hashlib.sha256(("poll:" + token).encode()).hexdigest()


def telegram_api(token: str, gateway: str | None = None):
    """gateway: the Cloudflare Worker URL (webhook mode). Without it, Telegram's getUpdates as before."""
    import requests

    base = f"https://api.telegram.org/bot{token}"

    def get_updates(offset):
        if gateway:
            r = requests.get(gateway.rstrip("/") + "/pending", params={"ack": offset},
                             headers={"Authorization": "Bearer " + poll_secret(token)}, timeout=20)
            r.raise_for_status()
            return [u for u in r.json().get("result", []) if u.get("update_id", -1) >= offset]
        r = requests.get(f"{base}/getUpdates", params={"offset": offset, "timeout": 0,
                                                       "allowed_updates": json.dumps(["message"])}, timeout=20)
        r.raise_for_status()
        return r.json().get("result", [])

    def send(chat_id, text, markup=None):
        body = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
        if markup:
            body["reply_markup"] = markup
        try:
            requests.post(f"{base}/sendMessage", json=body, timeout=20)
        except Exception as ex:  # one blocked user must not stop the rest
            print("telegram send failed:", ex)

    return get_updates, send


def ack(token: str, gateway: str | None, offset: int):
    """Webhook mode: tell the gateway which updates are done (deleted there). Best effort: the next pass acks again."""
    if not gateway:
        return
    import requests
    try:
        requests.get(gateway.rstrip("/") + "/pending", params={"ack": offset},
                     headers={"Authorization": "Bearer " + poll_secret(token)}, timeout=20)
    except Exception as ex:
        print("gateway ack failed:", ex)


def set_commands(token: str, owner: str | None, public: bool):
    """The '/' menu in Telegram. While /check is tested only the owner's chat lists it."""
    import requests

    base = f"https://api.telegram.org/bot{token}"
    full = [{"command": "check", "description": "Разбор любого тикера (ответ в течение 5 минут)"},
            {"command": "stop", "description": "Отписаться"}, {"command": "start", "description": "Подписаться"}]
    short = [c for c in full if c["command"] != "check"]
    try:
        requests.post(f"{base}/setMyCommands", json={"commands": full if public else short}, timeout=20)
        if owner and not public:
            requests.post(f"{base}/setMyCommands", json={"commands": full,
                                                         "scope": {"type": "chat", "chat_id": int(owner)}}, timeout=20)
    except Exception as ex:
        print("setMyCommands failed:", ex)


def run_load(path: Path) -> dict | None:
    """The subscriber list without reading new messages (the poll does that)."""
    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        return None
    try:
        return load(path, token)
    except Exception as ex:
        print("subscribers load failed:", ex)
        return None


def run_sync(path: Path) -> dict | None:
    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        return None
    data = load(path, token)
    get_updates, send = telegram_api(token)
    try:
        log = sync(token, data, send, get_updates, os.environ.get("TELEGRAM_CHAT_ID"))
        if log:
            print("subscribers:", " ".join(log), "· total", len(data["subs"]))
    except Exception as ex:
        print("subscriber sync skipped:", ex)
    save(path, token, data)
    return data
