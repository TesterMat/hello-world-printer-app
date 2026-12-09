"""Mapa powiązań biznesowych: automatycznie z dokumentów SEC (10-K / prospekt), z dowodem w postaci
dosłownego fragmentu dokumentu; do tego najwięksi akcjonariusze instytucjonalni (Yahoo) i lista startowa."""
from __future__ import annotations

import logging

from .. import llm, sec
from .collect import verify_quote
from .sec_ext import business_sections, html_to_text

log = logging.getLogger(__name__)

SYSTEM = """Z fragmentów dokumentu SEC wyodrębnij powiązania biznesowe spółki: konkurentów, dostawców, klientów,
partnerów, inwestorów, regulatorów. Każde powiązanie musi mieć "dowod" - fragment skopiowany ZNAK W ZNAK z dokumentu
(jest automatycznie weryfikowany; niezgodne są odrzucane). Nie dodawaj niczego spoza tekstu. Opis po polsku."""

SCHEMA = {"type": "object", "properties": {"relacje": {"type": "array", "items": {"type": "object", "properties": {
    "podmiot": {"type": "string"},
    "typ": {"type": "string", "enum": ["konkurent", "dostawca", "klient", "partner", "inwestor", "regulator", "inne"]},
    "opis": {"type": "string"}, "dowod": {"type": "string"}},
    "required": ["podmiot", "typ", "opis", "dowod"], "additionalProperties": False}}},
    "required": ["relacje"], "additionalProperties": False}

SEED = {
    "ANT": [("Amazon", "inwestor"), ("Alphabet/Google", "inwestor"), ("Nvidia", "dostawca"), ("OpenAI", "konkurent"),
            ("Microsoft", "partner"), ("xAI", "konkurent"), ("Meta", "konkurent")],
    "NVDA": [("AMD", "konkurent"), ("TSMC", "dostawca"), ("Microsoft", "klient"), ("Amazon", "klient"), ("Alphabet", "klient")],
}


def build(company: dict) -> dict:
    ticker = company["ticker"]
    out = {"ticker": ticker, "relacje": [], "zrodlo_dokumentu": None, "status": ""}
    for name, typ in SEED.get(ticker, []):
        out["relacje"].append({"podmiot": name, "typ": typ, "opis": "", "dowod": "", "zrodlo": "lista startowa - do weryfikacji"})
    filings = company.get("identity", {}).get("filings", [])
    doc = next((f for f in filings if f["form"] in ("10-K",)), None) or next(
        (f for f in filings if f["form"] in ("424B4", "S-1")), None)
    if not doc:
        out["status"] = "Brak 10-K/prospektu w SEC - mapa tylko z listy startowej"
        return out
    try:
        text = html_to_text(sec.get_text(doc["url"], limit=12_000_000))
        sections = business_sections(text)
        res = llm.structured(SYSTEM, f"SPÓŁKA: {company['name']} ({ticker})\nDOKUMENT: {doc['form']} {doc['date']}\n\n{sections}",
                             SCHEMA, effort="medium")
        if res:
            ok = [r for r in res["relacje"] if verify_quote(r["dowod"], sections)]
            for r in ok:
                r["zrodlo"] = f"SEC {doc['form']} {doc['date']}"
                r["url"] = doc["url"]
            out["relacje"] = ok + [r for r in out["relacje"] if r["podmiot"].lower() not in {x["podmiot"].lower() for x in ok}]
            out["status"] = f"Z dokumentu {doc['form']} {doc['date']}: {len(ok)} powiązań z dowodem ({len(res['relacje']) - len(ok)} odrzuconych bez dowodu)"
        else:
            out["status"] = "Analiza AI niedostępna - mapa tylko z listy startowej"
        out["zrodlo_dokumentu"] = doc["url"]
    except Exception as exc:
        out["status"] = f"Błąd pobierania dokumentu: {str(exc)[:80]}"
    try:
        import yfinance as yf
        h = yf.Ticker(ticker).institutional_holders
        if h is not None and len(h):
            for _, row in h.head(8).iterrows():
                out["relacje"].append({"podmiot": str(row.get("Holder")), "typ": "akcjonariusz",
                                       "opis": f"{float(row.get('pctHeld', 0)) * 100:.2f}% akcji" if row.get("pctHeld") else "",
                                       "dowod": "", "zrodlo": "Yahoo Finance (13F, z opóźnieniem)"})
    except Exception as exc:
        log.warning("Akcjonariusze %s: %s", ticker, exc)
    return out
