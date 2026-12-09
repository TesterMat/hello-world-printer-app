"""SEC: transakcje insiderów (Form 4), komunikaty 8-K (EX-99), dane XBRL, fragmenty 10-K/prospektu."""
from __future__ import annotations

import html
import logging
import re
import xml.etree.ElementTree as ET

from .. import sec

log = logging.getLogger(__name__)

TX_CODES = {"P": "kupno na rynku", "S": "sprzedaż na rynku", "A": "przyznanie (wynagrodzenie)",
            "M": "wykonanie opcji", "F": "akcje na podatek", "G": "darowizna", "D": "zbycie do emitenta",
            "C": "konwersja", "X": "wykonanie opcji"}


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>|</h\d>", "\n", raw)
    txt = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    txt = re.sub(r"[ \t\xa0]+", " ", txt)
    return re.sub(r"\n\s*\n+", "\n\n", txt).strip()


def _v(node, path):
    el = node.find(path)
    return el.text.strip() if el is not None and el.text else None


def parse_form4(xml_text: str) -> dict:
    """Właściciel, jego relacja ze spółką i transakcje z formularza 4. Flaga planu 10b5-1."""
    root = ET.fromstring(xml_text)
    owners = []
    for ro in root.findall("reportingOwner"):
        rel = ro.find("reportingOwnerRelationship")
        flags = {k: _v(rel, k) in ("1", "true") for k in ("isDirector", "isOfficer", "isTenPercentOwner", "isOther")} if rel is not None else {}
        owners.append({"name": _v(ro, "reportingOwnerId/rptOwnerName"), "officer_title": _v(rel, "officerTitle") if rel is not None else None,
                       **flags})
    plan = _v(root, "aff10b5One") in ("1", "true")
    footnotes = " ".join((f.text or "") for f in root.iter("footnote"))
    if re.search(r"10b5-1", footnotes, re.I):
        plan = True
    txs = []
    for t in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        code = _v(t, "transactionCoding/transactionCode")
        shares = _v(t, "transactionAmounts/transactionShares/value")
        price = _v(t, "transactionAmounts/transactionPricePerShare/value")
        txs.append({"date": _v(t, "transactionDate/value"), "code": code, "opis": TX_CODES.get(code, code),
                    "shares": float(shares) if shares else None, "price": float(price) if price else None,
                    "ad": _v(t, "transactionAmounts/transactionAcquiredDisposedCode/value"),
                    "after": _v(t, "postTransactionAmounts/sharesOwnedFollowingTransaction/value")})
    return {"owners": owners, "plan_10b5_1": plan, "transactions": txs}


def form4_trades(cik: str, filings: list[dict], limit: int = 15) -> list[dict]:
    out = []
    for f in [f for f in filings if f["form"] == "4"][:limit]:
        raw_doc = re.sub(r"^xslF345X\d+/", "", f.get("primary", ""))
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['accession']}/{raw_doc}"
        try:
            parsed = parse_form4(sec.get_text(url))
            out.append({"filed": f["date"], "url": f["url"], **parsed})
        except Exception as exc:
            log.warning("Form 4 %s: %s", url, exc)
    return out


def insiders_from_trades(trades: list[dict], ticker: str) -> list[dict]:
    """Automatyczna lista członków zarządu/rad/dużych akcjonariuszy z aktualnymi tytułami (z Form 4)."""
    people: dict[str, dict] = {}
    for t in sorted(trades, key=lambda x: x["filed"]):
        for o in t["owners"]:
            if not o.get("name"):
                continue
            role = o.get("officer_title") or ("Członek rady dyrektorów" if o.get("isDirector") else
                                              "Akcjonariusz >10%" if o.get("isTenPercentOwner") else "Insider")
            people[o["name"]] = {"name": o["name"], "role": role, "org": ticker, "type": "zarząd" if o.get("isOfficer") else
                                 "rada nadzorcza" if o.get("isDirector") else "akcjonariusz", "companies": [ticker],
                                 "zweryfikowano": t["filed"], "zrodlo": "SEC Form 4", "aliases": [o["name"].split()[0].title()]}
    return list(people.values())


def press_releases(cik: str, filings: list[dict], limit: int = 3, max_chars: int = 60000) -> list[dict]:
    """Treść załączników EX-99 do raportów 8-K (komunikaty wynikowe, oświadczenia zarządu)."""
    out = []
    for f in [f for f in filings if f["form"] == "8-K"][:limit]:
        base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['accession']}"
        try:
            idx = sec.get_json(f"{base}/index.json")
            exhibits = [i["name"] for i in idx["directory"]["item"]
                        if re.search(r"ex-?99", i["name"], re.I) and i["name"].lower().endswith((".htm", ".html", ".txt"))]
            for name in exhibits[:2]:
                text = html_to_text(sec.get_text(f"{base}/{name}"))[:max_chars]
                out.append({"date": f["date"], "url": f"{base}/{name}", "title": f"8-K {f['date']}: {name}", "text": text})
        except Exception as exc:
            log.warning("8-K %s: %s", base, exc)
    return out


XBRL_CONCEPTS = {
    "przychody": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    "zysk_brutto": ["GrossProfit"],
    "zysk_operacyjny": ["OperatingIncomeLoss"],
    "zysk_netto": ["NetIncomeLoss"],
    "przeplywy_operacyjne": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
}


def financial_facts(cik: str, per_concept: int = 10) -> dict:
    """Oficjalne dane z raportów (XBRL): ostatnie okresy dla kluczowych pozycji."""
    data = sec.get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")
    gaap = data.get("facts", {}).get("us-gaap", {})
    out = {}
    for key, names in XBRL_CONCEPTS.items():
        for n in names:
            units = gaap.get(n, {}).get("units", {}).get("USD")
            if units:
                rows = [{"start": u.get("start"), "end": u["end"], "val": u["val"], "form": u.get("form"),
                         "fp": u.get("fp"), "filed": u.get("filed")} for u in units if u.get("form") in ("10-Q", "10-K", "S-1", "424B4")]
                uniq = {(r["start"], r["end"]): r for r in rows}
                out[key] = sorted(uniq.values(), key=lambda r: r["end"])[-per_concept:]
                break
    return out


def business_sections(text: str, window: int = 2500, max_chars: int = 45000) -> str:
    """Fragmenty prospektu/10-K o konkurencji, klientach, dostawcach i partnerach."""
    keys = r"(competition|competitors|compete with|our customers|largest customer|suppliers|depend on|strategic partner|partnership|investment from|concentration)"
    chunks, last = [], -window
    for m in re.finditer(keys, text, re.I):
        if m.start() - last < window:
            continue
        chunks.append(text[max(0, m.start() - 300): m.start() + window])
        last = m.start()
        if sum(map(len, chunks)) > max_chars:
            break
    return "\n...\n".join(chunks)[:max_chars]
