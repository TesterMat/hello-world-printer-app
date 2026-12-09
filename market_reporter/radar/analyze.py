"""Analiza pojedynczej wypowiedzi (13 punktów) z weryfikacją cytatów i regułami dot. wyceny."""
from __future__ import annotations

import json

from .. import llm
from .collect import Item, verify_quote

SYSTEM = """Jesteś analitykiem RADARU wypowiedzi rynkowych. Piszesz po polsku, prostym językiem.
Analizujesz JEDNĄ publiczną wypowiedź/komunikat dotyczący spółek obserwowanych przez inwestora
(Anthropic - Nasdaq: ANT, Nvidia, Amazon, Alphabet, Microsoft) lub decyzji banku centralnego/regulatorów.

Zasady bezwzględne:
- NIE WYMYŚLAJ CYTATÓW. Pole "cytaty.oryginal" może zawierać wyłącznie fragment skopiowany ZNAK W ZNAK z dostarczonego
  TEKSTU ŹRÓDŁA (każdy cytat jest automatycznie sprawdzany; niezgodne są usuwane). Jeśli masz tylko nagłówek
  z agregatora, nie podawaj cytatów z wypowiedzi - opisz, co według nagłówka powiedziano, i zaznacz brak pełnej treści.
- Nie wyrywaj z kontekstu. Oddziel: FAKTY (sprawdzalne), DEKLARACJE ZARZĄDU (obietnice, plany), OPINIE (oceny osób),
  INTERPRETACJĘ AI (Twoje wnioski).
- Rozróżnij wpływ na KRÓTKOTERMINOWĄ CENĘ (nastroje) od wpływu na DŁUGOTERMINOWĄ WARTOŚĆ (przepływy pieniężne).
- Porównaj z WCZEŚNIEJSZYMI DEKLARACJAMI tej osoby/spółki (dostarczone) - wskaż zmiany narracji i sprzeczności.
  Uwzględnij transakcje insiderów (z flagą planu 10b5-1 - sprzedaż w ramach planu ustalonego wcześniej nie jest
  sygnałem tak silnym jak sprzedaż poza planem).
- "deklaracje_do_rejestru": tylko sprawdzalne w przyszłości obietnice/prognozy (przychody, marże, produkty, wzrost,
  rentowność). "termin_weryfikacji" w formacie RRRR-MM-DD, gdy da się go ustalić, w przeciwnym razie "".
  "wartosc_liczbowa" jako liczba w tekście (np. "0.25" dla 25%) lub "".
- "propozycja_wyceny": tylko gdy wypowiedź zawiera NOWE, KONKRETNE informacje o przychodach, marżach, kosztach,
  zadłużeniu, nakładach inwestycyjnych lub przewadze konkurencyjnej. Ton emocjonalny NIE jest podstawą zmiany.
  Parametry: g1, g2 (wzrost przychodów, ułamek), marginT (docelowa marża FCF, ułamek), r (stopa dyskontowa),
  revenue, shares, cash, debt (wartości bezwzględne). Podaj tylko parametry, które realnie się zmieniają.
- "istotna" = true tylko gdy wypowiedź realnie może wpłynąć na cenę lub wartość obserwowanych spółek.
  Rutynowe wpisy, marketing, powtórzenia znanych faktów = false.
- Związek czasowy z ruchem ceny nie oznacza przyczynowości.
- Nie wydawaj poleceń kupna/sprzedaży."""

KIER = {"type": "string", "enum": ["wzrost", "spadek", "neutralnie", "niepewnie"]}
SCHEMA = {
    "type": "object",
    "properties": {
        "istotna": {"type": "boolean"},
        "pewnosc": {"type": "integer"},
        "kto": {"type": "string"},
        "stanowisko": {"type": "string"},
        "kiedy_i_gdzie": {"type": "string"},
        "co_powiedzial": {"type": "string", "description": "wierne streszczenie; zaznacz, jeśli tylko na podstawie nagłówka"},
        "cytaty": {"type": "array", "items": {"type": "object", "properties": {
            "oryginal": {"type": "string"}, "tlumaczenie": {"type": "string"}},
            "required": ["oryginal", "tlumaczenie"], "additionalProperties": False}},
        "kontekst": {"type": "string"},
        "nowa_informacja": {"type": "string"},
        "zmiana_deklaracji": {"type": "object", "properties": {
            "czy": {"type": "string", "enum": ["tak", "nie", "nie wiadomo"]}, "wyjasnienie": {"type": "string"}},
            "required": ["czy", "wyjasnienie"], "additionalProperties": False},
        "dane_czy_obietnice": {"type": "string", "enum": ["konkretne dane finansowe", "obietnice/deklaracje", "mieszane", "brak"]},
        "warstwy": {"type": "object", "properties": {
            "fakty": {"type": "array", "items": {"type": "string"}},
            "deklaracje_zarzadu": {"type": "array", "items": {"type": "string"}},
            "opinie": {"type": "array", "items": {"type": "string"}},
            "interpretacja_ai": {"type": "array", "items": {"type": "string"}}},
            "required": ["fakty", "deklaracje_zarzadu", "opinie", "interpretacja_ai"], "additionalProperties": False},
        "wplyw_cena_krotko": {"type": "object", "properties": {"kierunek": KIER, "uzasadnienie": {"type": "string"}},
                              "required": ["kierunek", "uzasadnienie"], "additionalProperties": False},
        "wplyw_wartosc_dlugo": {"type": "object", "properties": {
            "kierunek": {"type": "string", "enum": ["pozytywny", "negatywny", "neutralny", "niejasny"]},
            "uzasadnienie": {"type": "string"}}, "required": ["kierunek", "uzasadnienie"], "additionalProperties": False},
        "wartosc_czy_nastroje": {"type": "string", "enum": ["wartość firmy", "nastroje rynku", "oba", "niejasne"]},
        "argumenty_przeciwne": {"type": "string"},
        "do_potwierdzenia": {"type": "array", "items": {"type": "string"}},
        "spolki": {"type": "array", "items": {"type": "string"}, "description": "tickery: ANT, NVDA, AMZN, GOOGL, MSFT"},
        "deklaracje_do_rejestru": {"type": "array", "items": {"type": "object", "properties": {
            "typ": {"type": "string", "enum": ["przychody", "marże", "produkt", "wzrost", "rentowność", "inne"]},
            "tresc": {"type": "string"}, "cytat": {"type": "string"}, "wartosc_liczbowa": {"type": "string"},
            "termin_weryfikacji": {"type": "string"}, "ticker": {"type": "string"}},
            "required": ["typ", "tresc", "cytat", "wartosc_liczbowa", "termin_weryfikacji", "ticker"], "additionalProperties": False}},
        "propozycja_wyceny": {"type": "object", "properties": {
            "czy": {"type": "boolean"}, "ticker": {"type": "string"},
            "zmiany": {"type": "array", "items": {"type": "object", "properties": {
                "parametr": {"type": "string", "enum": ["g1", "g2", "marginT", "r", "revenue", "shares", "cash", "debt"]},
                "nowa_wartosc": {"type": "string"}, "uzasadnienie": {"type": "string"}},
                "required": ["parametr", "nowa_wartosc", "uzasadnienie"], "additionalProperties": False}},
            "niepewnosc": {"type": "string", "enum": ["niska", "średnia", "wysoka"]}},
            "required": ["czy", "ticker", "zmiany", "niepewnosc"], "additionalProperties": False},
        "zapowiedziane_wydarzenia": {"type": "array", "items": {"type": "object", "properties": {
            "kto": {"type": "string"}, "co": {"type": "string"}, "data_iso": {"type": "string"}, "gdzie": {"type": "string"}},
            "required": ["kto", "co", "data_iso", "gdzie"], "additionalProperties": False}},
    },
    "required": ["istotna", "pewnosc", "kto", "stanowisko", "kiedy_i_gdzie", "co_powiedzial", "cytaty", "kontekst",
                 "nowa_informacja", "zmiana_deklaracji", "dane_czy_obietnice", "warstwy", "wplyw_cena_krotko",
                 "wplyw_wartosc_dlugo", "wartosc_czy_nastroje", "argumenty_przeciwne", "do_potwierdzenia", "spolki",
                 "deklaracje_do_rejestru", "propozycja_wyceny", "zapowiedziane_wydarzenia"],
    "additionalProperties": False,
}


def build_prompt(it: Item, context: dict) -> str:
    full = len(it.text) >= 400
    return (
        f"ŹRÓDŁO: {it.source} ({'oficjalne' if it.official else 'agregator/media - niezweryfikowane'}), typ: {it.source_type}\n"
        f"URL: {it.url}\nOPUBLIKOWANO (UTC): {it.published}\n"
        f"ROZPOZNANE OSOBY: {', '.join(it.people) or 'brak'}; SPÓŁKI: {', '.join(it.companies) or 'brak'}\n"
        f"PEŁNA TREŚĆ DOSTĘPNA: {'tak' if full else 'NIE - tylko nagłówek/streszczenie, nie podawaj cytatów wypowiedzi'}\n\n"
        f"TYTUŁ:\n{it.title}\n\nTEKST ŹRÓDŁA:\n{it.text or '(brak)'}\n\n"
        f"KONTEKST (profil osoby, wcześniejsze deklaracje, transakcje insiderów, model wyceny):\n"
        f"{json.dumps(context, ensure_ascii=False, default=str)[:30000]}"
    )


def enforce_rules(a: dict, it: Item) -> dict:
    """Twarde reguły w kodzie: tylko dosłowne cytaty; bez zmian wyceny z samych nastrojów."""
    source_text = f"{it.title}\n{it.text}"
    kept = [c for c in a["cytaty"] if verify_quote(c["oryginal"], source_text)]
    a["cytaty_odrzucone"] = len(a["cytaty"]) - len(kept)
    a["cytaty"] = kept
    for d in a["deklaracje_do_rejestru"]:
        if d["cytat"] and not verify_quote(d["cytat"], source_text):
            d["cytat"] = ""
            d["cytat_odrzucony"] = True
    p = a["propozycja_wyceny"]
    if p["czy"] and (a["wartosc_czy_nastroje"] not in ("wartość firmy", "oba")
                     or a["dane_czy_obietnice"] not in ("konkretne dane finansowe", "mieszane")):
        p["czy"] = False
        p["odrzucono"] = "Brak nowych konkretnych danych o wartości - wyceny nie zmienia się na podstawie tonu wypowiedzi."
    a["pelna_tresc"] = len(it.text) >= 400
    return a


def analyze(it: Item, context: dict) -> dict | None:
    a = llm.structured(SYSTEM, build_prompt(it, context), SCHEMA, effort="medium")
    return enforce_rules(a, it) if a else None
