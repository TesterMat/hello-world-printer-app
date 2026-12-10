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
    "ANT": 2.0, "AMZN": 1.5, "GOOGL": 1.5, "NVDA": 2.0, "MSFT": 1.5, "CRM": 2.0,
    "AMD": 2.5, "AVGO": 2.5, "TSM": 2.0, "ASML": 2.0, "META": 2.0, "ORCL": 2.5,
    "^TNX": 2.0, "CL=F": 2.0, "BTC-USD": 3.0, "USDPLN=X": 0.7,
}
SEEN_TTL_HOURS = 36
PILLARS = {"polityka": "🏛 Polityka", "kapital": "💵 Kapitał", "technologia": "🧠 Technologia",
           "ekonomia": "📊 Ekonomia", "psychologia": "🎭 Psychologia"}

CATEGORIES = [
    "zmiana wartości fundamentalnej", "rozbieżność ceny i wartości", "nowy kontrakt", "zmiana polityki państwa",
    "zmiana globalnej płynności", "zmiana kosztu kapitału", "przełom technologiczny", "zmiana przewagi konkurencyjnej",
    "decyzja zarządu", "nowe IPO", "lock-up i podaż akcji", "zmiana indeksowa", "nietypowa reakcja rynku",
    "zmiana oczekiwań inwestorów", "pogorszenie fundamentów", "potencjalna okazja wymagająca dalszej analizy", "inne",
]

SIGNAL_SCHEMA = {
    "type": "object",
    "properties": {
        "istotny": {"type": "boolean", "description": "czy warto teraz powiadomić inwestora"},
        "pewnosc": {"type": "integer", "description": "0-100, uczciwie skalibrowana"},
        "co_sie_wydarzylo": {"type": "string", "description": "fakty, z nazwą źródła"},
        "dlaczego_wazne": {"type": "string", "description": "dlaczego to ważne dla obserwowanych spółek, prostym językiem"},
        "wartosc_czy_nastroje": {"type": "string", "enum": ["wartość firmy", "nastroje rynku", "oba", "niejasne"]},
        "kierunek_ceny": {"type": "string", "enum": ["wzrost", "spadek", "neutralnie", "niepewnie"],
                          "description": "możliwy krótkoterminowy kierunek ceny"},
        "spolki": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"},
                    "kierunek": {"type": "string", "enum": ["wzrost", "spadek", "neutralnie"]},
                    "dlaczego": {"type": "string"},
                },
                "required": ["ticker", "kierunek", "dlaczego"],
                "additionalProperties": False,
            },
        },
        "argumenty_przeciwne": {"type": "string"},
        "do_potwierdzenia": {"type": "string", "description": "co wymaga sprawdzenia w źródle oficjalnym"},
        "zrodla": {"type": "array", "items": {"type": "string"}, "description": "tytuły i źródła użytych nagłówków"},
        "kategoria": {"type": "string", "enum": CATEGORIES, "description": "jedna, najlepiej pasująca kategoria sygnału"},
        "niepewnosc": {"type": "string", "enum": ["niska", "średnia", "wysoka"],
                       "description": "wysoka, gdy źródło jest nieoficjalne lub brakuje liczb"},
        "filary": {
            "type": "object",
            "description": "wpływ przez pięć filarów; dla filaru bez dowodów wpisz pusty tekst - nie wymuszaj wpływu",
            "properties": {k: {"type": "string"} for k in PILLARS},
            "required": list(PILLARS),
            "additionalProperties": False,
        },
        "kontrakt": {
            "type": "object",
            "description": "wypełnij, gdy wydarzenie dotyczy umowy lub zamówienia",
            "properties": {
                "rodzaj": {"type": "string", "enum": ["nie dotyczy", "list intencyjny", "umowa ramowa", "podpisany kontrakt",
                                                      "maksymalny limit zamówień", "zrealizowane przychody", "niejasne"]},
                "strony": {"type": "string"},
                "wartosc": {"type": "string", "description": "kwota i waluta dokładnie jak w źródle, albo pusty tekst"},
                "czego_nie_wiemy": {"type": "string", "description": "np. część gwarantowana, harmonogram, marża, warunki anulowania"},
            },
            "required": ["rodzaj", "strony", "wartosc", "czego_nie_wiemy"],
            "additionalProperties": False,
        },
    },
    "required": ["istotny", "pewnosc", "co_sie_wydarzylo", "dlaczego_wazne", "wartosc_czy_nastroje",
                 "kierunek_ceny", "spolki", "argumenty_przeciwne", "do_potwierdzenia", "zrodla", "filary", "kontrakt",
                 "kategoria", "niepewnosc"],
    "additionalProperties": False,
}

SYSTEM = """Jesteś agentem alertów inwestora indywidualnego (piszesz po polsku, prostym językiem).
Co 15 minut dostajesz NOWE nagłówki (od poprzedniego skanu, w tym wypowiedzi prezesów, Fed i polityków)
oraz ruchy cen. Obserwowane spółki: Anthropic (Nasdaq: ANT, debiut 19.11.2026), Nvidia, Amazon, Alphabet, Microsoft.
Zasady:
- Opieraj się wyłącznie na dostarczonych danych. Nie wymyślaj faktów, liczb ani cytatów.
- Nagłówki pochodzą z agregatora i są niezweryfikowane - wskaż, co trzeba potwierdzić.
- Rozróżnij: czy wydarzenie zmienia WARTOŚĆ firmy (przyszłe przepływy pieniężne), czy głównie NASTROJE (cenę).
  Optymistyczny wywiad prezesa to zwykle nastroje; duży kontrakt czy trwała zmiana marż - wartość.
- "istotny" = true tylko gdy coś realnie może ruszyć ceną: dane makro (CPI, NFP, Fed), niespodzianki w wynikach,
  duże kontrakty/finansowanie, regulacje, lock-up/zmiany indeksów, ważne wypowiedzi zarządów, wyraźne ruchy cen/VIX.
  Rutynowe artykuły i komentarze = false.
- "pewnosc" kalibruj uczciwie: rynek jest w dużej mierze nieprzewidywalny; >75 tylko przy bardzo wyraźnym
  katalizatorze potwierdzonym ruchem cen. Zaznacz, jeśli wydarzenie może być już w cenie.
- Pięć filarów (polityka, kapitał, technologia, ekonomia, psychologia): opisz wpływ tylko tam, gdzie dane go pokazują.
  Filar bez dowodów zostaw pusty. Sektor technologii i AI jest priorytetem.
- "kategoria": "potencjalna okazja wymagająca dalszej analizy" oznacza tylko temat do sprawdzenia, nie zachętę
  do kupna. "rozbieżność ceny i wartości" wybieraj tylko, gdy w danych jest wycena, z którą można porównać cenę.
- Debiuty (IPO): w "co_sie_wydarzylo" nazwij status: plotka, deklaracja zarządu, oficjalne zgłoszenie (S-1/F-1),
  potwierdzony termin, odroczenie albo anulowanie. Doniesienie prasowe bez dokumentu to plotka. Oddzielaj sprzedaż
  istniejących akcji od emisji nowych. Nie podawaj wyceny ani danych finansowych, których nie ma w źródle.
- Efekt łańcuchowy: jeśli wydarzenie u jednej spółki dotyka dostawców, klientów lub konkurentów, wymień ich
  w "spolki" i w "dlaczego" zaznacz, czy powiązanie wynika ze źródła, czy jest hipotezą.
- Kontrakty: wartość kontraktu to nie zysk. Rozróżnij list intencyjny, umowę ramową, podpisany kontrakt,
  maksymalny limit zamówień i faktyczne przychody. Kwotę podaj tylko, jeśli jest w nagłówku. Wypisz, czego nie wiemy.
- Brak związku przyczynowego tylko na podstawie zbieżności w czasie.
- Nie wydawaj poleceń kupna/sprzedaży."""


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


def level_triggers(quotes: dict, prev_quotes: dict, watchlist: list) -> list[str]:
    """Progi cenowe użytkownika z watchlist.json - alert przy przekroczeniu (raz, w momencie przejścia)."""
    hits = []
    for c in watchlist:
        t, q = c["ticker"], quotes.get(c["ticker"])
        if not q:
            continue
        price, prev = q["price"], prev_quotes.get(t)
        above, below = (c.get("alerts") or {}).get("above"), (c.get("alerts") or {}).get("below")
        if above and price >= above and (prev is None or prev < above):
            hits.append(f"{c['name']} ({t}) przekroczył Twój próg {above} USD: kurs {price:,.2f}")
        if below and price <= below and (prev is None or prev > below):
            hits.append(f"{c['name']} ({t}) spadł poniżej Twojego progu {below} USD: kurs {price:,.2f}")
    return hits


def render_alert(now: datetime, signal: dict | None, triggers: list, quotes: dict, new_news: list,
                 levels: list | None = None) -> str:
    pl = now.astimezone(config.PL_TZ)
    lines = [f"⚡ ALERT {pl:%H:%M} (czas PL, {pl:%d.%m})"]
    for lv in levels or []:
        lines.append(f"🎯 {lv}")
    if signal:
        lines += [
            "",
            *([f"🏷 {signal['kategoria'].capitalize()} · niepewność: {signal.get('niepewnosc', '?')}"] if signal.get("kategoria") else []),
            f"❓ Co się wydarzyło? {signal['co_sie_wydarzylo']}",
            f"💡 Dlaczego to ważne? {signal['dlaczego_wazne']}",
            f"⚖️ Wartość czy nastroje? {signal['wartosc_czy_nastroje'].upper()}",
            f"{ARROWS.get(signal['kierunek_ceny'], '')} Możliwy kierunek ceny: {signal['kierunek_ceny']} "
            f"(pewność {signal['pewnosc']}%)",
        ]
        for i in signal["spolki"]:
            lines.append(f"  {ARROWS.get(i['kierunek'], '')} {i['ticker']}: {i['dlaczego']}")
        pillars = [(PILLARS[k], v) for k, v in (signal.get("filary") or {}).items() if k in PILLARS and v.strip()]
        if pillars:
            lines += ["", "Pięć filarów:"] + [f"{name}: {v}" for name, v in pillars]
        k = signal.get("kontrakt") or {}
        if k.get("rodzaj", "nie dotyczy") != "nie dotyczy":
            lines += ["", f"📝 Kontrakt ({k['rodzaj']}): {k.get('strony', '')}" + (f", {k['wartosc']}" if k.get("wartosc") else ""),
                      "   Wartość kontraktu to nie zysk." + (f" Nie wiemy: {k['czego_nie_wiemy']}" if k.get("czego_nie_wiemy") else "")]
        lines += ["", f"↔️ Argumenty przeciwne: {signal['argumenty_przeciwne']}",
                  f"🔎 Do potwierdzenia: {signal['do_potwierdzenia']}"]
        if signal["zrodla"]:
            lines += ["Źródła:"] + [f"• {z}" for z in signal["zrodla"][:5]]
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
    levels = level_triggers(quotes, prev_quotes, config.WATCHLIST)

    for i in all_items:
        seen.setdefault(i.key, now.isoformat())
    new_state = {"time": now.isoformat(), "seen": seen,
                 "quotes": {**prev_quotes, **{t: q["price"] for t, q in quotes.items()}}}

    if first_run:
        log.info("Pierwszy skan - zapisuję stan bazowy, bez alertu.")
        return None, new_state
    log.info("Nowe newsy: %d, wyzwalacze cenowe: %d", len(new_news), len(triggers))
    if not new_news and not triggers and not levels:
        return None, new_state

    signal = ai_signal(new_news, quotes, moves) if new_news or triggers else None
    new_state["last_signal"] = signal
    min_conf = int(os.environ.get("ALERT_MIN_CONFIDENCE", "60"))
    ai_alert = bool(signal and signal["istotny"] and signal["pewnosc"] >= min_conf)
    if signal:
        log.info("Sygnał: %s %s%% istotny=%s", signal["kierunek_ceny"], signal["pewnosc"], signal["istotny"])
    if not (ai_alert or triggers or levels):
        return None, new_state
    return render_alert(now, signal if ai_alert else None, triggers, quotes, new_news, levels), new_state


def scan_window(now: datetime) -> bool:
    """Skanujemy w dni robocze 7:00-23:59 czasu polskiego (Europa, przed sesją USA, sesja, tuż po)."""
    if os.environ.get("SCAN_ALWAYS") == "1":  # tryb lokalny: całą dobę
        return True
    pl = now.astimezone(config.PL_TZ)
    return pl.weekday() < 5 and 7 <= pl.hour <= 23
