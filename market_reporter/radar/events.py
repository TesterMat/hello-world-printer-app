"""Wydarzenia: zaplanowane (kalendarz, zapowiedzi z wiadomości, własne), przypomnienia przed i analiza po."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from .. import config, llm

USER_EVENTS = Path(__file__).resolve().parent.parent / "events.json"

POST_SYSTEM = """Przygotuj analizę PO wydarzeniu (konferencja, wyniki, decyzja Fed, prezentacja) na podstawie
dostarczonych materiałów (komunikaty, analizy wypowiedzi, nagłówki). Po polsku, prostym językiem.
Nie wymyślaj liczb ani cytatów. Porównaj z wcześniejszymi deklaracjami. Oddziel wpływ na cenę od wpływu na wartość."""

POST_SCHEMA = {"type": "object", "properties": {
    "co_sie_wydarzylo": {"type": "string"}, "kluczowe_liczby": {"type": "array", "items": {"type": "string"}},
    "zgodnosc_z_wczesniejszymi_deklaracjami": {"type": "string"},
    "dlaczego_wazne": {"type": "string"},
    "wartosc_czy_nastroje": {"type": "string", "enum": ["wartość firmy", "nastroje rynku", "oba", "niejasne"]},
    "do_potwierdzenia": {"type": "array", "items": {"type": "string"}}},
    "required": ["co_sie_wydarzylo", "kluczowe_liczby", "zgodnosc_z_wczesniejszymi_deklaracjami", "dlaczego_wazne",
                 "wartosc_czy_nastroje", "do_potwierdzenia"], "additionalProperties": False}


def eid(e: dict) -> str:
    return hashlib.sha1(f"{e['title']}|{e['date'][:16]}".encode()).hexdigest()[:12]


def _parse(d: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(d.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=config.PL_TZ)
    except (ValueError, AttributeError):
        return None


def user_events() -> list[dict]:
    try:
        return json.loads(USER_EVENTS.read_text(encoding="utf-8")).get("events", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def scheduled(calendar: list, announced: list, now: datetime) -> list[dict]:
    out = []
    for e in calendar:
        if e["type"] in ("earnings", "fomc"):
            out.append({**e, "companies": [e["title"].split(": ")[-1]] if e["type"] == "earnings" else ["*"],
                        "remind_minutes": 60, "analyze_after": True, "origin": "kalendarz"})
    for a in announced:
        if _parse(a.get("data_iso", "")):
            out.append({"title": f"{a['kto']}: {a['co']}", "date": a["data_iso"], "type": "zapowiedz",
                        "source": a.get("zrodlo", "wiadomości"), "url": a.get("url", ""), "confirmed": False,
                        "note": f"Zapowiedź z wiadomości ({a.get('gdzie', '')}) - termin niepotwierdzony.",
                        "companies": a.get("spolki", []), "remind_minutes": 60, "analyze_after": True, "origin": "radar"})
    for u in user_events():
        out.append({"type": "wlasne", "source": "Twoje wydarzenie (events.json)", "url": "", "confirmed": True,
                    "remind_minutes": 60, "analyze_after": True, "origin": "użytkownik", **u})
    for e in out:
        e["id"] = eid(e)
    lo = (now - timedelta(days=3)).isoformat()
    return sorted({e["id"]: e for e in out if (e["date"] or "") >= lo[:10]}.values(), key=lambda e: e["date"])


def reminders_due(events: list, sent: list, now: datetime) -> list[dict]:
    due = []
    for e in events:
        t = _parse(e["date"])
        if t and e["id"] not in sent and timedelta(0) <= t - now <= timedelta(minutes=e.get("remind_minutes", 60)):
            due.append(e)
    return due


def post_due(events: list, done: list, now: datetime) -> list[dict]:
    out = []
    for e in events:
        t = _parse(e["date"])
        if t and e.get("analyze_after") and e["id"] not in done and t + timedelta(hours=2) <= now <= t + timedelta(hours=48):
            out.append(e)
    return out


def post_analysis(e: dict, materials: dict) -> dict | None:
    content = json.dumps({"wydarzenie": e, "materialy": materials}, ensure_ascii=False, default=str)[:120000]
    return llm.structured(POST_SYSTEM, content, POST_SCHEMA, effort="high")
