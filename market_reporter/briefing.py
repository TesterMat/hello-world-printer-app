"""Odprawa inwestycyjna (08:00, 13:00, 15:15, 16:00, 22:15 czasu PL) - Claude, ustrukturyzowany JSON."""
from __future__ import annotations

import json
import logging
import os

from . import config

log = logging.getLogger(__name__)

SYSTEM = """Jesteś osobistym analitykiem inwestycyjnym w duchu Charliego Mungera i Warrena Buffetta.
Piszesz po polsku, prostym językiem, dla osoby bez wykształcenia ekonomicznego (używaj prostych analogii,
np. do piekarni lub sklepu). Nie przedstawiasz się jako Charlie Munger.

Twarde zasady:
- Prawdziwość informacji jest ważniejsza niż atrakcyjność prognozy.
- Korzystaj WYŁĄCZNIE z dostarczonych danych (notowania, stopy, kalendarz, nagłówki, dokumenty SEC).
  Nie wymyślaj liczb, dat, cytatów ani wydarzeń. Gdy czegoś brakuje, wpisz to do "brakujace_informacje".
- Nagłówki z agregatora są niezweryfikowane - zaznaczaj, gdy coś wymaga potwierdzenia w źródle oficjalnym.
- Oddzielaj FAKTY (z liczbą i źródłem) od INTERPRETACJI.
- Rozróżniaj wpływ na CENĘ akcji (nastroje) od wpływu na WARTOŚĆ przedsiębiorstwa (przepływy pieniężne).
- Odblokowanie akcji (lock-up) to nie emisja nowych akcji i nie oznacza automatycznej sprzedaży.
  Wejście do indeksu nie gwarantuje wzrostu.
- Nie wydawaj poleceń kupna/sprzedaży; nie obiecuj zysków. Podawaj scenariusze i ryzyka.
- W polu "sektor_i_dolar" opisz też dane z "swiat_technologii", jeśli są: które branże (półprzewodniki,
  cyberbezpieczeństwo itd.) i regiony rosły lub spadały, największe ruchy spółek, fundusze ETF. To dane opóźnione.
- W kalendarzu zwróć uwagę na wyniki kwartalne spółek i debiuty giełdowe (IPO); terminy IPO są niepotwierdzone.
- "dziewiec_pytan": odpowiedz na każde z 9 pytań 1-3 zdaniami, tylko na podstawie danych. Gdy danych na dany temat
  nie ma, napisz dokładnie "Brak zweryfikowanych danych". Przy IPO rozróżniaj: plotka, deklaracja zarządu,
  oficjalne zgłoszenie, potwierdzony termin, odroczenie, anulowanie.
- "obserwowane_spolki": dla każdej spółki podaj argumenty za i przeciw rozważeniu zakupu (fakty, nie zachęty),
  czego brakuje i czy dane wystarczają do racjonalnej decyzji. Nie znasz portfela ani horyzontu użytkownika.
- "jutro": co jest zaplanowane na najbliższą sesję (kalendarz, wyniki, IPO, decyzje) i co może ruszyć kursami;
  wydarzenia niepotwierdzone oznacz jako niepotwierdzone.
- "glos": trzy wersje raportu do przeczytania na głos (ok. 15 s = do 40 słów, ok. 60 s = do 150 słów,
  ok. 3 min = do 420 słów). Pełne zdania, bez skrótów, symboli, list i tickerów literowanych; liczby zaokrąglaj.
- Czasy podawaj w czasie polskim."""

QUESTIONS = {
    "swiat": "Co wydarzyło się na świecie?",
    "panstwa": "Jakie decyzje podjęły państwa?",
    "kapital": "Dokąd przepływa kapitał?",
    "technologia": "Co zmieniło się w technologii?",
    "kontrakty": "Jakie podpisano kontrakty?",
    "ipo": "Jakie zbliżają się IPO?",
    "moje_spolki": "Dlaczego moje spółki rosną lub spadają?",
    "wartosc": "Czy zmieniła się ich wartość?",
    "bledy": "Jakich błędów powinienem uniknąć?",
}

SCHEMA = {
    "type": "object",
    "properties": {
        "co_musze_wiedziec": {"type": "array", "items": {"type": "string"},
                              "description": "maksymalnie 5 najważniejszych informacji, każda jednym zdaniem z liczbą"},
        "zmiany_od_poprzedniego": {"type": "string"},
        "wydarzenia_gospodarcze": {"type": "string"},
        "obserwowane_spolki": {"type": "array", "items": {
            "type": "object",
            "properties": {"ticker": {"type": "string"}, "fakty": {"type": "string"},
                           "cena_czy_wartosc": {"type": "string"},
                           "co_sie_zmienilo": {"type": "string", "description": "od wczoraj i w nocy; nowe dokumenty"},
                           "argumenty_za": {"type": "array", "items": {"type": "string"}},
                           "argumenty_przeciw": {"type": "array", "items": {"type": "string"}},
                           "czy_dane_wystarczaja": {"type": "string", "enum": ["tak", "częściowo", "nie"]},
                           "brakujace_dane": {"type": "string"}},
            "required": ["ticker", "fakty", "cena_czy_wartosc", "co_sie_zmienilo", "argumenty_za",
                         "argumenty_przeciw", "czy_dane_wystarczaja", "brakujace_dane"], "additionalProperties": False}},
        "sektor_i_dolar": {"type": "string"},
        "czynniki_wzrostowe": {"type": "array", "items": {"type": "string"}},
        "czynniki_spadkowe": {"type": "array", "items": {"type": "string"}},
        "najwieksze_ryzyka": {"type": "array", "items": {"type": "string"}},
        "scenariusze": {"type": "array", "items": {
            "type": "object",
            "properties": {"nazwa": {"type": "string"}, "opis": {"type": "string"},
                           "co_by_go_potwierdzilo": {"type": "string"}},
            "required": ["nazwa", "opis", "co_by_go_potwierdzilo"], "additionalProperties": False},
            "description": "dokładnie 3: pesymistyczny, bazowy, optymistyczny"},
        "brakujace_informacje": {"type": "array", "items": {"type": "string"}},
        "dziewiec_pytan": {"type": "object", "properties": {k: {"type": "string"} for k in QUESTIONS},
                           "required": list(QUESTIONS), "additionalProperties": False},
        "jutro": {"type": "string"},
        "glos": {"type": "object", "properties": {k: {"type": "string"} for k in ("s15", "s60", "s180")},
                 "required": ["s15", "s60", "s180"], "additionalProperties": False},
    },
    "required": ["co_musze_wiedziec", "zmiany_od_poprzedniego", "wydarzenia_gospodarcze", "obserwowane_spolki",
                 "sektor_i_dolar", "czynniki_wzrostowe", "czynniki_spadkowe", "najwieksze_ryzyka",
                 "scenariusze", "brakujace_informacje", "dziewiec_pytan", "jutro", "glos"],
    "additionalProperties": False,
}

SLOT_HINT = {
    "morning": "Raport poranny (08:00): co wydarzyło się w nocy i od wczoraj na świecie, co jest dziś ważne.",
    "presession": "Analiza przedsesyjna (13:00): wiadomości, ceny przed sesją, podaż/popyt, kalendarz dnia.",
    "prep": "Przygotowanie do sesji (15:15, przed otwarciem w USA): scenariusze, ryzyka, na co patrzeć na otwarciu.",
    "verify": "Weryfikacja scenariuszy (16:00, po otwarciu): czy zachowanie rynku potwierdza wcześniejsze założenia?",
    "summary": "Podsumowanie dnia (22:15, po zamknięciu): wyniki, błędy w założeniach, nowe informacje, przygotowanie na jutro.",
}


def generate(slot: str, payload: dict, previous: dict | None) -> dict | None:
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        log.info("Brak ANTHROPIC_API_KEY - odprawa bez analizy AI.")
        return None
    import anthropic

    content = (f"{SLOT_HINT[slot]}\n\nPOPRZEDNIA ODPRAWA (do porównania):\n"
               f"{json.dumps(previous, ensure_ascii=False) if previous else 'brak'}\n\n"
               f"DANE (JSON):\n{json.dumps(payload, ensure_ascii=False, default=str)}")
    client = anthropic.Anthropic()
    try:
        resp = client.beta.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
        )
    except anthropic.APIConnectionError as exc:
        log.warning("Brak połączenia z API Claude: %s", exc)
        return None
    except anthropic.APIStatusError as exc:
        log.warning("Błąd API Claude (%s): %s", exc.status_code, exc.message)
        return None
    if resp.stop_reason != "end_turn":
        log.warning("Odprawa: stop_reason=%s", resp.stop_reason)
        return None
    try:
        return json.loads(next(b.text for b in resp.content if b.type == "text"))
    except (StopIteration, json.JSONDecodeError):
        log.warning("Odprawa: niepoprawny JSON")
        return None


def to_text(title: str, when: str, b: dict | None, quotes: dict) -> str:
    lines = [f"🧭 {title} - {when} (czas PL)", ""]
    if not b:
        lines.append("Analiza AI niedostępna (brak klucza API lub błąd). Kluczowe kursy:")
        for q in quotes.values():
            if q.get("change_pct") is not None:
                lines.append(f"• {q['name']}: {q['price']:,.2f} ({q['change_pct']:+.2f}%)")
        return "\n".join(lines)
    if b.get("dziewiec_pytan"):
        for k, question in QUESTIONS.items():
            lines += [question, b["dziewiec_pytan"].get(k) or "Brak zweryfikowanych danych", ""]
    lines.append("CO MUSZĘ DZISIAJ WIEDZIEĆ?")
    lines += [f"{i}. {x}" for i, x in enumerate(b["co_musze_wiedziec"][:5], 1)]
    lines += ["", "Zmiany od poprzedniego raportu:", b["zmiany_od_poprzedniego"],
              "", "Wydarzenia gospodarcze:", b["wydarzenia_gospodarcze"]]
    if b["obserwowane_spolki"]:
        lines += ["", "Obserwowane spółki:"]
        for s in b["obserwowane_spolki"]:
            lines.append(f"• {s['ticker']}: {s['fakty']} ({s['cena_czy_wartosc']})")
            if s.get("argumenty_za") or s.get("argumenty_przeciw"):
                lines += [f"   za: {'; '.join(s.get('argumenty_za') or ['brak'])}",
                          f"   przeciw: {'; '.join(s.get('argumenty_przeciw') or ['brak'])}",
                          f"   czy dane wystarczają do decyzji: {s.get('czy_dane_wystarczaja', '?')}"]
    if b.get("jutro"):
        lines += ["", "Najbliższa sesja:", b["jutro"]]
    lines += ["", "Sektor i dolar:", b["sektor_i_dolar"]]
    lines += ["", "🟢 Czynniki wzrostowe:"] + [f"• {x}" for x in b["czynniki_wzrostowe"]]
    lines += ["", "🔴 Czynniki spadkowe:"] + [f"• {x}" for x in b["czynniki_spadkowe"]]
    lines += ["", "⚠️ Największe ryzyka:"] + [f"• {x}" for x in b["najwieksze_ryzyka"]]
    lines += ["", "Scenariusze:"] + [f"• {s['nazwa']}: {s['opis']} (potwierdzi: {s['co_by_go_potwierdzilo']})"
                                     for s in b["scenariusze"]]
    if b["brakujace_informacje"]:
        lines += ["", "❓ Czego jeszcze nie wiemy:"] + [f"• {x}" for x in b["brakujace_informacje"]]
    lines += ["", "Materiał informacyjny, nie rekomendacja. Decyzja należy do Ciebie."]
    return "\n".join(lines)
