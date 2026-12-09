"""Analiza Claude: z faktów i liczb robi zwięzłe wnioski po polsku."""
from __future__ import annotations

import json
import logging
import os

from . import config

log = logging.getLogger(__name__)

SYSTEM = """Jesteś analitykiem rynków finansowych piszącym po polsku dla inwestora indywidualnego.
Dostajesz wyłącznie fakty: notowania, stopy procentowe i nagłówki wiadomości z ostatnich godzin.
Zasady:
- Opieraj się tylko na dostarczonych danych; nie wymyślaj liczb ani wydarzeń. Gdy czegoś brakuje, napisz to.
- Oddzielaj fakty (z liczbami) od interpretacji.
- Anthropic jest notowany na Nasdaq (ticker ANT, debiut 19.11.2026). Oceniaj wpływ newsów na ANT
  i powiązane spółki (Amazon, Alphabet, Nvidia, Microsoft, Salesforce) oraz sektor AI.
- Pisz zwięźle, zwykłym tekstem (bez Markdown), maksymalnie ok. 250 słów.
Struktura:
1. Najważniejsze w 3 punktach
2. Anthropic i AI - co nowego i co może z tego wynikać
3. Makro/stopy (Fed, rentowności, inflacja) - kierunek i znaczenie
4. Na co uważać / co obserwować w najbliższych godzinach (konkretne poziomy i wydarzenia)
Nie dawaj poleceń kupna/sprzedaży; wskazuj ryzyka i scenariusze."""

MODE_HINT = {
    "premarket": "To raport PRZED OTWARCIEM sesji w USA. Skup się na tym, co nastąpiło od wczoraj i czego oczekiwać dziś.",
    "intraday": "To GODZINNA AKTUALIZACJA w trakcie sesji. Skup się na tym, co ZMIENIŁO się od poprzedniego raportu.",
    "close": "To PODSUMOWANIE PO ZAMKNIĘCIU sesji. Oceń cały dzień i co z niego wynika na jutro.",
}


def build_payload(mode, quotes, rates, changes) -> str:
    news = {s: [{"tytul": i.title, "zrodlo": i.source, "czas": i.published} for i in items[:12]]
            for s, items in changes["new_news"].items()}
    data = {
        "notowania": {q["name"]: {"kurs": round(q["price"], 4),
                                  "zmiana_dd_proc": None if q["change_pct"] is None else round(q["change_pct"], 2),
                                  "zmiana_od_ost_raportu_proc": None if t not in changes["moves_since_last"]
                                  else round(changes["moves_since_last"][t], 2)}
                      for t, q in quotes.items()},
        "stopy_fred": {r["name"]: {"wartosc": r["value"], "poprzednia": r["prev"], "data": r["date"]}
                       for r in rates.values()},
        "newsy": news,
    }
    return f"{MODE_HINT[mode]}\n\nDANE (JSON):\n{json.dumps(data, ensure_ascii=False)}"


def analyze(mode, quotes, rates, changes) -> str | None:
    """Zwraca analizę albo None, gdy brak klucza API / błąd (raport idzie wtedy bez analizy)."""
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        log.info("Brak ANTHROPIC_API_KEY - pomijam analizę AI.")
        return None
    import anthropic

    client = anthropic.Anthropic()
    try:
        response = client.beta.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=16000,
            system=SYSTEM,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": build_payload(mode, quotes, rates, changes)}],
        )
    except anthropic.APIConnectionError as exc:
        log.warning("Brak połączenia z API Claude: %s", exc)
        return None
    except anthropic.APIStatusError as exc:
        log.warning("Błąd API Claude (%s): %s", exc.status_code, exc.message)
        return None
    if response.stop_reason == "refusal":
        log.warning("Claude odmówił analizy.")
        return None
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    return text or None
