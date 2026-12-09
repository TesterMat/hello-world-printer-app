"""Wiarygodność zarządu: rejestr deklaracji, rozliczanie ich z oficjalnymi wynikami (SEC XBRL),
porównanie słów z transakcjami na własnych akcjach (Form 4, z uwzględnieniem planów 10b5-1)."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta

from .. import llm

EVAL_SYSTEM = """Rozliczasz wcześniejsze deklaracje zarządu z faktami. Piszesz po polsku.
Używaj WYŁĄCZNIE dostarczonych danych (oficjalne dane finansowe z raportów SEC/XBRL, nagłówki wiadomości).
Dla każdej deklaracji: status i krótkie uzasadnienie z konkretnymi liczbami i nazwą źródła.
Jeśli dane nie pozwalają ocenić - "brak danych"; jeśli termin jeszcze nie minął lub raport nie został opublikowany - "za wcześnie".
Zapowiedź produktu jest spełniona tylko, gdy nagłówki potwierdzają faktyczną premierę."""

EVAL_SCHEMA = {
    "type": "object",
    "properties": {"oceny": {"type": "array", "items": {"type": "object", "properties": {
        "id": {"type": "string"},
        "status": {"type": "string", "enum": ["spełniona", "niespełniona", "częściowo", "za wcześnie", "brak danych"]},
        "uzasadnienie": {"type": "string"}}, "required": ["id", "status", "uzasadnienie"], "additionalProperties": False}}},
    "required": ["oceny"], "additionalProperties": False,
}


def claim_id(c: dict) -> str:
    return hashlib.sha1(f"{c['osoba']}|{c['tresc']}|{c['data']}".encode()).hexdigest()[:12]


def add_claims(registry: list, analysis: dict, statement_id: str, published: str, url: str) -> int:
    n = 0
    known = {c["id"] for c in registry}
    for d in analysis.get("deklaracje_do_rejestru", []):
        c = {"osoba": analysis["kto"], "stanowisko": analysis["stanowisko"], "ticker": d["ticker"], "typ": d["typ"],
             "tresc": d["tresc"], "cytat": d["cytat"], "wartosc": d["wartosc_liczbowa"],
             "termin": d["termin_weryfikacji"] or None, "data": published[:10], "zrodlo": url,
             "wypowiedz_id": statement_id, "status": "oczekuje", "ocena": None}
        c["id"] = claim_id(c)
        if c["id"] not in known:
            registry.append(c)
            n += 1
    return n


def due_claims(registry: list, today: str) -> list:
    return [c for c in registry if c["status"] in ("oczekuje", "za wcześnie") and c["termin"] and c["termin"] <= today]


def evaluate(claims: list, facts_by_ticker: dict, headlines: list[str]) -> list[dict]:
    if not claims:
        return []
    content = json.dumps({"deklaracje": [{k: c[k] for k in ("id", "osoba", "ticker", "typ", "tresc", "wartosc", "termin", "data")}
                                         for c in claims],
                          "oficjalne_dane_finansowe_xbrl": {t: facts_by_ticker.get(t) for t in {c["ticker"] for c in claims}},
                          "naglowki": headlines[:80]}, ensure_ascii=False, default=str)
    out = llm.structured(EVAL_SYSTEM, content, EVAL_SCHEMA, effort="high")
    return out["oceny"] if out else []


def _match_insider(person: str, owner: str) -> bool:
    p, o = person.lower().split(), owner.lower().replace(",", " ").split()
    return bool(p) and p[-1] in o and (len(p) < 2 or p[0][:3] in " ".join(o))


def person_summary(name: str, claims: list, statements: list, trades: list) -> dict:
    mine = [c for c in claims if c["osoba"] == name]
    counts = {}
    for c in mine:
        counts[c["status"]] = counts.get(c["status"], 0) + 1
    flags = []
    if counts.get("niespełniona", 0) >= 2:
        flags.append(f"Powtarzające się niespełnione obietnice: {counts['niespełniona']}.")
    changes = [s for s in statements if s["analiza"]["kto"] == name and s["analiza"]["zmiana_deklaracji"]["czy"] == "tak"]
    if changes:
        flags.append(f"Zmiany narracji wykryte w {len(changes)} wypowiedziach.")
    own_trades = [t for t in trades if any(_match_insider(name, o.get("name") or "") for o in t["owners"])]
    positive = [s for s in statements if s["analiza"]["kto"] == name and s["analiza"]["wplyw_wartosc_dlugo"]["kierunek"] == "pozytywny"]
    for t in own_trades:
        sells = [x for x in t["transactions"] if x["code"] == "S"]
        if not sells or t["plan_10b5_1"]:
            continue
        for s in positive:
            d = (datetime.fromisoformat(sells[0]["date"]) - datetime.fromisoformat(s["published"][:10])).days if sells[0]["date"] else None
            if d is not None and 0 <= d <= 30:
                flags.append(f"Sprzedaż akcji poza planem 10b5-1 ({sells[0]['date']}) {d} dni po optymistycznej wypowiedzi - sprawdź kontekst.")
                break
    return {"deklaracje": len(mine), "statusy": counts, "sygnaly": flags,
            "transakcje": [{"data": x["date"], "opis": x["opis"], "akcje": x["shares"], "cena": x["price"],
                            "plan_10b5_1": t["plan_10b5_1"], "url": t["url"]}
                           for t in own_trades for x in t["transactions"]][:20]}


def recent_cutoff(now: datetime, days: int = 400) -> str:
    return (now - timedelta(days=days)).date().isoformat()
