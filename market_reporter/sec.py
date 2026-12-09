"""SEC EDGAR: weryfikacja tożsamości instrumentu (CIK, nazwa prawna, giełda) i ostatnie dokumenty.

SEC wymaga nagłówka User-Agent z nazwą i adresem e-mail: ustaw zmienną SEC_USER_AGENT,
np. "RationalInvestor jan.kowalski@example.com". Bez niej zapytania mogą być odrzucane (403).
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request

log = logging.getLogger(__name__)

# Formularze istotne dla inwestora
FORMS = {
    "8-K": "Raport bieżący (istotne zdarzenie)",
    "10-Q": "Raport kwartalny",
    "10-K": "Raport roczny",
    "4": "Transakcja osoby z zarządu/insidera",
    "S-1": "Prospekt rejestracyjny",
    "424B4": "Prospekt ostateczny (warunki IPO, lock-up)",
    "SC 13G": "Pakiet >5% akcji (inwestor pasywny)",
    "SC 13D": "Pakiet >5% akcji (inwestor aktywny)",
    "13F-HR": "Portfel inwestora instytucjonalnego",
    "DEF 14A": "Materiały na walne zgromadzenie",
    "144": "Zamiar sprzedaży akcji przez insidera",
}


def get_json(url: str):
    return _get_json(url)


def _get_json(url: str):
    ua = os.environ.get("SEC_USER_AGENT", "RationalInvestor research (configure SEC_USER_AGENT)")
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def get_text(url: str, limit: int = 2_000_000) -> str:
    ua = os.environ.get("SEC_USER_AGENT", "RationalInvestor research (configure SEC_USER_AGENT)")
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=40) as resp:
        return resp.read(limit).decode("utf-8", "ignore")


def ticker_map() -> dict[str, dict]:
    data = _get_json("https://www.sec.gov/files/company_tickers_exchange.json")
    fields = data["fields"]  # ["cik","name","ticker","exchange"]
    return {row[fields.index("ticker")].upper(): dict(zip(fields, row)) for row in data["data"]}


def identity_and_filings(ticker: str, tmap: dict, expected_name: str, limit: int = 40) -> dict:
    """Weryfikuje: ticker istnieje w EDGAR, nazwa prawna zawiera oczekiwaną nazwę, giełda."""
    row = tmap.get(ticker.upper())
    if not row:
        return {"verified": False, "status": f"Brak tickera {ticker} w SEC EDGAR - brak zweryfikowanych danych",
                "filings": []}
    cik = str(row["cik"]).zfill(10)
    name_ok = expected_name.lower() in str(row["name"]).lower()
    out = {
        "verified": name_ok,
        "status": "Zweryfikowano w SEC EDGAR" if name_ok else
                  f"UWAGA: ticker {ticker} należy do '{row['name']}', a nie '{expected_name}'",
        "cik": cik, "legal_name": row["name"], "exchange": row.get("exchange"),
        "source": "SEC EDGAR", "url": f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}",
        "filings": [],
    }
    try:
        sub = _get_json(f"https://data.sec.gov/submissions/CIK{cik}.json")
        recent = sub["filings"]["recent"]
        for i, form in enumerate(recent["form"]):
            if form in FORMS:
                acc = recent["accessionNumber"][i].replace("-", "")
                out["filings"].append({
                    "form": form, "opis": FORMS[form], "date": recent["filingDate"][i],
                    "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{recent['primaryDocument'][i]}",
                    "accession": acc, "primary": recent["primaryDocument"][i],
                })
                if len(out["filings"]) >= limit:
                    break
    except Exception as exc:
        log.warning("EDGAR submissions %s: %s", ticker, exc)
    return out
