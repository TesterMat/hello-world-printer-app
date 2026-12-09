"""Skaner co 10-15 min: nowe newsy + ruchy cen -> sygnał (wzrost/spadek) i alert.

Alert wysyłany jest tylko, gdy:
  * Claude oceni sygnał jako istotny z pewnością >= ALERT_MIN_CONFIDENCE (domyślnie 60), albo
  * ruch ceny od poprzedniego skanu przekroczy próg (reguła twarda, działa też bez AI).
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta

from . import config, report

log = logging.getLogger(__name__)

# Progi ruchu od poprzedniego skanu (w %), po przekroczeniu -> alert bez względu na AI
MOVE_THRESHOLDS = {
    "^GSPC": 0.5, "^IXIC": 0.7, "ES=F": 0.5, "NQ=F": 0.7, "^VIX": 8.0,
    "AMZN": 1.5, "GOOGL": 1.5, "NVDA": 2.0, "MSFT": 1.5, "CRM": 2.0,
    "^TNX": 2.0, "CL=F": 2.0, "BTC-USD": 3.0, "USDPLN=X": 0.7,
}
SEEN_TTL_HOURS = 36

SIGNAL_SCHEMA = {
    "type": "object",
    "properties": {
        "kierunek": {"type": "string", "enum": ["wzrost", "spadek", "neutralnie", "niepewnie"]},
        "pewnosc": {"type": "integer", "description": "0-100"},
        "istotny": {"type": "boolean", "description": "czy warto teraz powiadomić inwestora"},
        "horyzont": {"type": "string"},
        "instrumenty": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nazwa": {"type": "string"},
                    "kierunek": {"type": "string", "enum": ["wzrost", "spadek", "neutralnie"]},
                    "dlaczego": {"type": "string"},
                },
                "required": ["nazwa", "kierunek", "dlaczego"],
                "additionalProperties": False,
            },
        },
        "kluczowe_newsy": {"type": "array", "items": {"type": "string"}},
        "uzasadnienie": {"type": "string"},
        "ryzyka": {"type": "string"},
    },
    "required": ["kierunek", "pewnosc", "istotny", "horyzont", "instrumenty",
                 "kluczowe_newsy", "uzasadnienie", "ryzyka"],
    "additionalProperties": False,
}

SYSTEM = """Jesteś agentem rynkowym inwestora indywidualnego (piszesz po polsku). Co 15 minut dostajesz
NOWE nagłówki (od poprzedniego skanu) i ruchy cen. Oceń, czy w najbliższych godzinach rynek USA
(i spółki powiązane z Anthropic: Amazon, Alphabet, Nvidia, Microsoft, Salesforce) może pójść w górę czy w dół.
Zasady:
- Opieraj się wyłącznie na dostarczonych danych. Nie wymyślaj faktów ani liczb.
- "istotny" = true tylko dla rzeczy, które realnie mogą ruszyć ceną: dane makro (CPI, NFP, Fed),
  niespodzianki w wynikach, duże transakcje/finansowanie, regulacje, wydarzenia geopolityczne,
  wyraźne ruchy cen/VIX. Rutynowe artykuły i komentarze = false.
- "pewnosc" kalibruj uczciwie: rynek jest w dużej mierze nieprzewidywalny; >75 tylko przy bardzo
  wyraźnym katalizatorze potwierdzonym ruchem cen.
- Gdy nagłówki dotyczą już wycenionego zdarzenia (cena dawno zareagowała), zaznacz to.
- Nie wydawaj poleceń kupna/sprzedaży - podawaj kierunek, uzasadnienie i ryzyka. Zwięźle."""


def _prune_seen(seen: dict, now: datetime) -> dict:
    cutoff = (now - timedelta(hours=SEEN_TTL_HOURS)).isoformat()
    return {k: t for k, t in seen.items() if t >= cutoff}


def price_triggers(quotes: dict, prev_quotes: dict) -> list[tuple[str, float]]:
    hits = []
    for t, thr in MOVE_THRESHOLDS.items():
        if t in quotes and prev_quotes.get(t):
            mv = (quotes[t]["price"] / prev_quotes[t] - 1) * 100
            if abs(mv) >= thr:
                hits.append((t, mv))
    return hits


def ai_signal(new_news: list, quotes: dict, moves: dict) -> dict | None:
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        return None
    import anthropic

    data = {
        "nowe_newsy": [{"sekcja": i.section, "tytul": i.title, "zrodlo": i.source, "czas": i.published}
                       for i in new_news[:40]],
        "notowania": {q["name"]: {"kurs": round(q["price"], 4),
                                  "zmiana_dd_proc": None if q["change_pct"] is None else round(q["change_pct"], 2),
                                  "zmiana_od_ost_skanu_proc": round(moves[t], 2) if t in moves else None}
                      for t, q in quotes.items()},
    }
    client = anthropic.Anthropic()
    try:
        resp = client.beta.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": "medium",
                           "format": {"type": "json_schema", "schema": SIGNAL_SCHEMA}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": json.dumps(data, ensure_ascii=False)}],
        )
    except anthropic.APIConnectionError as exc:
        log.warning("Brak połączenia z API Claude: %s", exc)
        return None
    except anthropic.APIStatusError as exc:
        log.warning("Błąd API Claude (%s): %s", exc.status_code, exc.message)
        return None
    if resp.stop_reason != "end_turn":
        log.warning("Nieoczekiwany stop_reason: %s", resp.stop_reason)
        return None
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        log.warning("Niepoprawny JSON od Claude")
        return None


ARROWS = {"wzrost": "🟢▲", "spadek": "🔴▼", "neutralnie": "⚪", "niepewnie": "🟡?"}


def render_alert(now: datetime, signal: dict | None, triggers: list, quotes: dict, new_news: list) -> str:
    ny = now.astimezone(config.NY_TZ)
    lines = [f"⚡ ALERT RYNKOWY {ny:%H:%M} NY ({ny:%d.%m})"]
    if signal:
        lines += [
            f"{ARROWS.get(signal['kierunek'], '')} Kierunek: {signal['kierunek'].upper()} "
            f"(pewność {signal['pewnosc']}%, horyzont: {signal['horyzont']})",
            "",
            signal["uzasadnienie"],
        ]
        if signal["instrumenty"]:
            lines.append("")
            for i in signal["instrumenty"]:
                lines.append(f"{ARROWS.get(i['kierunek'], '')} {i['nazwa']}: {i['dlaczego']}")
        if signal["kluczowe_newsy"]:
            lines += ["", "Kluczowe newsy:"] + [f"• {n}" for n in signal["kluczowe_newsy"]]
        lines += ["", f"⚠️ Ryzyka: {signal['ryzyka']}"]
    if triggers:
        lines += ["", "Ruchy cen od poprzedniego skanu (~15 min):"]
        for t, mv in triggers:
            lines.append(f"• {quotes[t]['name']}: {report._fmt_pct(mv)} (kurs {report._fmt_num(quotes[t]['price'])})")
    if not signal and new_news:
        lines += ["", "Nowe nagłówki:"] + [f"• {i.title} [{i.source}]" for i in new_news[:8]]
    lines += ["", "Ocena probabilistyczna, nie rekomendacja inwestycyjna."]
    return "\n".join(lines)


def run_scan(now: datetime, news_by_section: dict, quotes: dict, state: dict) -> tuple[str | None, dict]:
    """Zwraca (tekst alertu albo None, nowy stan)."""
    seen = _prune_seen(state.get("seen", {}), now)
    prev_quotes = state.get("quotes", {})
    all_items = [i for items in news_by_section.values() for i in items]
    first_run = not state
    new_news = [i for i in all_items if i.key not in seen]
    moves = {t: (q["price"] / prev_quotes[t] - 1) * 100 for t, q in quotes.items() if prev_quotes.get(t)}
    triggers = price_triggers(quotes, prev_quotes)

    for i in all_items:
        seen.setdefault(i.key, now.isoformat())
    new_state = {"time": now.isoformat(), "seen": seen,
                 "quotes": {**prev_quotes, **{t: q["price"] for t, q in quotes.items()}}}

    if first_run:
        log.info("Pierwszy skan - zapisuję stan bazowy, bez alertu.")
        return None, new_state
    log.info("Nowe newsy: %d, wyzwalacze cenowe: %d", len(new_news), len(triggers))
    if not new_news and not triggers:
        return None, new_state

    signal = ai_signal(new_news, quotes, moves) if new_news or triggers else None
    min_conf = int(os.environ.get("ALERT_MIN_CONFIDENCE", "60"))
    ai_alert = bool(signal and signal["istotny"] and signal["pewnosc"] >= min_conf)
    if signal:
        log.info("Sygnał: %s %s%% istotny=%s", signal["kierunek"], signal["pewnosc"], signal["istotny"])
    if not (ai_alert or triggers):
        return None, new_state
    return render_alert(now, signal, triggers, quotes, new_news), new_state


def scan_window(now: datetime) -> bool:
    """Skanujemy w dni robocze 7:00-17:59 NY (przed sesją, sesja, tuż po)."""
    ny = now.astimezone(config.NY_TZ)
    return ny.weekday() < 5 and 7 <= ny.hour <= 17
