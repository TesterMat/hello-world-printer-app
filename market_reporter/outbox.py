"""Kolejka powiadomień: priorytety, bez powtórek, limit częstotliwości, ponawianie, historia i statusy kanałów.

Każde powiadomienie trafia do pliku (nie ginie przy restarcie) i do każdego włączonego kanału:
Telegram, e-mail, WhatsApp, Web Push. Status "dostarczona" ustawia wyłącznie potwierdzenie dostawcy.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger(__name__)
INFO, WARN, CRIT = "INFORMACJA", "OSTRZEŻENIE", "KRYTYCZNE"
LEVELS = (INFO, WARN, CRIT)
ICON = {INFO: "ℹ️", WARN: "⚠️", CRIT: "🚨"}
BACKOFF = (60, 300, 900, 3600)          # sekundy między próbami; po ostatniej wysyłka jest nieudana
KEEP, DEDUP_HOURS = 200, 24
DONE = ("przyjęta", "wysłana", "dostarczona", "przeczytana", "nieudana")


def classify(subject: str) -> str:
    """Priorytet, gdy nadawca go nie podał."""
    if subject.startswith(("Poziom kupna", "Agent ma problem")):
        return CRIT
    if subject.startswith(("ALERT", "RADAR", "Cena", "Wartość", "Przerwa w monitoringu")) or "od szczytu" in subject:
        return WARN
    return INFO


def link(page: str = "", ticker: str | None = None) -> str | None:
    """Link do panelu. Zawiera tylko symbol spółki - żadnych kwot ani danych portfela."""
    base = os.environ.get("APP_URL", "").strip().rstrip("/")
    if not base:
        return None
    if ticker:
        from urllib.parse import quote
        return f"{base}/wykres/?t={quote(ticker)}"
    return f"{base}/{page.strip('/')}/" if page else base + "/"


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class Outbox:
    def __init__(self, path: Path, senders: dict, clock=lambda: datetime.now(timezone.utc), fallback=None):
        """senders: nazwa -> (czy_włączony(), wyślij(item) -> identyfikator lub None). fallback: gdy brak kanałów."""
        self.path, self.senders, self.clock, self.fallback = Path(path), senders, clock, fallback
        self.lock = threading.RLock()

    # --- plik -------------------------------------------------------------------------------------
    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {"items": [], "health": {}}

    def _save(self, doc: dict) -> None:
        doc["items"] = doc["items"][:KEEP]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    # --- przyjęcie powiadomienia ------------------------------------------------------------------
    def submit(self, subject: str, text: str, priority: str | None = None, link: str | None = None,
               short: str | None = None) -> str:
        """Zwraca: 'przyjęte', 'powtórka' albo 'limit'."""
        now = self.clock()
        priority = priority if priority in LEVELS else classify(subject)
        key = hashlib.sha1(f"{subject}\n{text}".encode("utf-8")).hexdigest()
        with self.lock:
            doc = self._load()
            since = (now - timedelta(hours=DEDUP_HOURS)).isoformat()
            if any(i["key"] == key and i["time"] >= since for i in doc["items"]):
                return "powtórka"
            hour = (now - timedelta(hours=1)).isoformat()
            recent = sum(1 for i in doc["items"] if i["time"] >= hour and not i.get("skipped"))
            item = {"id": key[:12], "key": key, "time": now.isoformat(), "subject": subject, "text": text,
                    "priority": priority, "link": link, "short": short, "channels": {}}
            if priority != CRIT and recent >= _int("ALERTS_PER_HOUR", 20):
                item["skipped"] = "limit częstotliwości - widoczne tylko w historii"
                doc["items"].insert(0, item)
                self._save(doc)
                return "limit"
            active = [n for n, (on, _) in self.senders.items() if on()]
            min_wa = os.environ.get("WHATSAPP_MIN_PRIORITY", INFO)
            for n in active:
                if n == "whatsapp" and min_wa in LEVELS and LEVELS.index(priority) < LEVELS.index(min_wa):
                    item["channels"][n] = {"status": f"pominięta: poniżej progu {min_wa}", "attempts": 0}
                else:
                    item["channels"][n] = {"status": "w kolejce", "attempts": 0}
            doc["items"].insert(0, item)
            self._save(doc)
            if not active and self.fallback:
                self.fallback(subject, text)
        self.flush()
        return "przyjęte"

    # --- wysyłka i ponawianie ---------------------------------------------------------------------
    def _whatsapp_budget(self, doc: dict, now: datetime, priority: str) -> bool:
        limit = _int("WHATSAPP_DAILY_LIMIT", 30)
        day = (now - timedelta(hours=24)).isoformat()
        used = sum(1 for i in doc["items"] if i["time"] >= day and (i["channels"].get("whatsapp") or {}).get("id"))
        return used < (limit if priority == CRIT else max(0, limit - 5))   # 5 wiadomości rezerwy na krytyczne

    def flush(self) -> None:
        now = self.clock()
        with self.lock:
            doc, changed = self._load(), False
            for item in reversed(doc["items"]):          # od najstarszych
                for name, ch in item["channels"].items():
                    if ch["status"] not in ("w kolejce", "ponawiam") or ch.get("next", "") > now.isoformat():
                        continue
                    sender = self.senders.get(name)
                    if not sender or not sender[0]():
                        continue
                    changed = True
                    if name == "whatsapp" and not self._whatsapp_budget(doc, now, item["priority"]):
                        ch["status"] = "pominięta: dzienny limit kosztów"
                        continue
                    ch["attempts"] += 1
                    health = doc.setdefault("health", {}).setdefault(name, {})
                    try:
                        mid = sender[1](item)
                        # WhatsApp: przyjęcie przez API to jeszcze nie dostarczenie - czekamy na webhook
                        ch.update(status="przyjęta" if name == "whatsapp" else "wysłana", id=mid, sent=now.isoformat())
                        ch.pop("error", None)
                        health.update(ok=now.isoformat(), fails=0)
                    except Exception as exc:
                        err = str(exc)[:200]
                        health.update(error=err, error_time=now.isoformat(), fails=health.get("fails", 0) + 1)
                        if ch["attempts"] > len(BACKOFF):
                            ch.update(status="nieudana", error=err)
                            log.error("Powiadomienie %s przez %s nieudane: %s", item["id"], name, err)
                        else:
                            ch.update(status="ponawiam", error=err,
                                      next=(now + timedelta(seconds=BACKOFF[ch["attempts"] - 1])).isoformat())
            if changed:
                self._save(doc)

    def apply_status(self, message_id: str, status: str, error: str = "") -> bool:
        """Status z webhooka dostawcy (WhatsApp)."""
        order = ["przyjęta", "wysłana", "dostarczona", "przeczytana"]
        with self.lock:
            doc = self._load()
            for item in doc["items"]:
                ch = item["channels"].get("whatsapp")
                if ch and ch.get("id") == message_id:
                    if status == "nieudana":
                        ch.update(status="nieudana", error=error)
                    elif status in order and (ch["status"] not in order or order.index(status) > order.index(ch["status"])):
                        ch["status"] = status
                    ch["confirmed"] = self.clock().isoformat()
                    self._save(doc)
                    return True
        return False

    def history(self, n: int = 60) -> dict:
        """Historia dla aplikacji - bez numeru telefonu, kluczy i identyfikatorów dostawców."""
        doc = self._load()
        return {"health": doc.get("health", {}),
                "items": [{"time": i["time"], "subject": i["subject"], "priority": i["priority"], "link": i.get("link"),
                           "skipped": i.get("skipped"),
                           "channels": {k: {"status": v["status"], "attempts": v["attempts"], "error": v.get("error")}
                                        for k, v in i["channels"].items()}} for i in doc["items"][:n]]}


_default: Outbox | None = None


def set_default(box: Outbox) -> None:
    global _default
    _default = box


def default() -> Outbox | None:
    return _default
