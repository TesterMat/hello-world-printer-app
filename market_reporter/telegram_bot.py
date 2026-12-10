"""Odbieranie pytań i screenshotów z Telegrama (tryb lokalny). Odpowiada tylko właścicielowi (TELEGRAM_CHAT_ID)."""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.parse
import urllib.request

from datetime import datetime, timezone

from . import charlie, notify, plan, price_alerts, world

log = logging.getLogger(__name__)
API = "https://api.telegram.org"
HELP = ("Jestem Charlie. Napisz pytanie albo wyślij screenshot (np. z XTB), możesz dodać podpis z pytaniem.\n"
        "/krotko <pytanie> - sam wniosek\n/pelny <pytanie> - pełny raport\n/status - czy agent działa\n"
        "/kup ANT 110 10000 - daj znać, gdy kurs spadnie do 110 USD (kwota w zł opcjonalna)\n/plan - moje poziomy\n"
        "/usun ANT 110 - usuń poziom\n/alert NVDA 5 1h - alert zmiany ceny (więcej: /alerty)\n\n"
        "Odpowiadam na podstawie danych zebranych przez agenta, bez przeglądania internetu na żywo. "
        "Notowania są opóźnione. To nie jest rekomendacja inwestycyjna.")


def _get(url: str, timeout: int = 70) -> bytes:
    return urllib.request.urlopen(url, timeout=timeout).read()


def extract(update: dict, owner_chat: str) -> dict | None:
    """Zwraca {'text', 'file_id'} dla wiadomości właściciela; obce czaty ignoruje."""
    m = update.get("message") or {}
    if str((m.get("chat") or {}).get("id")) != str(owner_chat):
        return None
    file_id, media = None, "image/jpeg"
    if m.get("photo"):
        file_id = max(m["photo"], key=lambda p: p.get("file_size") or p.get("width", 0))["file_id"]
    elif (m.get("document") or {}).get("mime_type", "").startswith("image/"):
        file_id, media = m["document"]["file_id"], m["document"]["mime_type"]
    text = (m.get("text") or m.get("caption") or "").strip()
    if not text and not file_id:
        return None
    return {"text": text, "file_id": file_id, "media_type": media}


def download(token: str, file_id: str) -> bytes:
    info = json.loads(_get(f"{API}/bot{token}/getFile?file_id={urllib.parse.quote(file_id)}", 30))
    return _get(f"{API}/file/bot{token}/{info['result']['file_path']}", 60)


def handle(msg: dict, get_state, token: str, fetch=download) -> str:
    low = msg["text"].lower()
    if low in ("/start", "/help", "/pomoc"):
        return HELP
    if low == "/status":
        st = get_state()
        src = "\n".join(f"• {k}: {v}" for k, v in list((st.get("source_status") or {}).items())[:12])
        return f"Ostatni cykl: {st.get('daemon_last_cycle', 'jeszcze nie było')}\n{src or 'Brak informacji o źródłach.'}"
    st = get_state()
    quotes = {**world.quotes(st), **(st.get("last_quotes") or {})}
    reply = (price_alerts.command(msg["text"], quotes, datetime.now(timezone.utc))
             or plan.command(msg["text"], quotes, datetime.now(timezone.utc)))
    if reply:
        return reply
    image = fetch(token, msg["file_id"]) if msg.get("file_id") else None
    return charlie.answer(msg["text"], get_state(), image, msg.get("media_type", "image/jpeg"))


def poll_forever(get_state, stop: threading.Event | None = None) -> None:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return
    offset = 0
    try:  # pomiń wiadomości wysłane, gdy agent nie działał - nie odpowiadamy na stare pytania
        old = json.loads(_get(f"{API}/bot{token}/getUpdates?timeout=0&offset=-1", 30)).get("result", [])
        offset = old[-1]["update_id"] + 1 if old else 0
    except Exception as exc:
        log.warning("Telegram: start nasłuchu: %s", exc)
    log.info("Charlie nasłuchuje pytań na Telegramie.")
    while not (stop and stop.is_set()):
        try:
            res = json.loads(_get(f"{API}/bot{token}/getUpdates?timeout=50&offset={offset}")).get("result", [])
        except Exception as exc:
            log.warning("Telegram: %s", str(exc).replace(token, "***"))
            time.sleep(15)
            continue
        for up in res:
            offset = up["update_id"] + 1
            msg = extract(up, chat)
            if not msg:
                continue
            try:
                notify.send_telegram(handle(msg, get_state, token))
            except Exception as exc:
                log.exception("Charlie: %s", str(exc).replace(token, "***"))
                try:
                    notify.send_telegram("Nie udało się przygotować odpowiedzi. Spróbuj ponownie za chwilę.")
                except Exception:
                    pass


def start(get_state) -> threading.Thread | None:
    if not (os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID")):
        return None
    t = threading.Thread(target=poll_forever, args=(get_state,), daemon=True, name="charlie-telegram")
    t.start()
    return t
