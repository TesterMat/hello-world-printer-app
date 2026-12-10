"""Widok 'Świat': spółki technologiczne z wielu krajów (lista w world.json).

Dane z Yahoo Finance: darmowe, opóźnione, w walucie lokalnej giełdy. Odświeżane co 30 minut.
Symbol, dla którego Yahoo nie zwróci danych, jest pomijany i trafia na listę 'missing'.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger(__name__)
REFRESH = timedelta(minutes=30)
CURRENCY = {"AS": "EUR", "DE": "EUR", "PA": "EUR", "HE": "EUR", "MI": "EUR", "ST": "SEK", "WA": "PLN", "L": "GBp",
            "TW": "TWD", "KS": "KRW", "T": "JPY", "HK": "HKD", "NS": "INR", "AX": "AUD", "JO": "ZAc", "TO": "CAD"}


def universe() -> list[dict]:
    return json.loads((Path(__file__).parent / "world.json").read_text(encoding="utf-8"))["companies"]


def tickers() -> set[str]:
    return {c["ticker"] for c in universe()}


def currency(ticker: str) -> str:
    return CURRENCY.get(ticker.rsplit(".", 1)[1], "USD") if "." in ticker else "USD"


def summarize(closes: list[tuple[str, float]]) -> dict | None:
    """closes: [(data, zamknięcie)] rosnąco. Zmiana dzienna, miesięczna (21 sesji) i od szczytu z okresu."""
    if not closes:
        return None
    vals = [c for _, c in closes]
    price, peak = vals[-1], max(vals)

    def chg(back: int) -> float | None:
        return (price / vals[-1 - back] - 1) * 100 if len(vals) > back and vals[-1 - back] else None
    return {"price": price, "as_of": closes[-1][0], "change_pct": chg(1), "change_1m": chg(21),
            "peak": peak, "from_peak": (price / peak - 1) * 100 if peak else None}


def fetch() -> tuple[list[dict], list[str]]:
    import yfinance as yf

    uni = universe()
    data = yf.download([c["ticker"] for c in uni], period="1y", interval="1d", progress=False,
                       auto_adjust=False, group_by="ticker", threads=True)
    rows, missing = [], []
    for c in uni:
        try:
            s = data[c["ticker"]]["Close"].dropna()
            summary = summarize([(str(i.date()), float(v)) for i, v in s.items()])
        except Exception:
            summary = None
        if summary:
            rows.append({**c, **summary, "currency": currency(c["ticker"])})
        else:
            missing.append(c["ticker"])
    return rows, missing


def update(now: datetime, state: dict, fetcher=fetch) -> None:
    """Odświeża state['world'] najwyżej raz na 30 minut; przy błędzie zostawia poprzednie dane."""
    w = state.get("world") or {}
    try:
        if w.get("rows") and now - datetime.fromisoformat(w["updated"]) < REFRESH:
            return
    except (KeyError, ValueError):
        pass
    try:
        rows, missing = fetcher()
    except Exception as exc:
        log.warning("Widok Świat: pobranie nieudane: %s", exc)
        return
    if missing:
        log.warning("Widok Świat: brak danych dla %s", ", ".join(missing))
    if rows:
        state["world"] = {"updated": now.isoformat(), "rows": rows, "missing": missing,
                          "source": "Yahoo Finance (dane opóźnione, waluta lokalna)"}


def quotes(state: dict) -> dict:
    """Notowania w formacie planu kupna (do alertów /kup dla spółek spoza USA)."""
    w = state.get("world") or {}
    return {r["ticker"]: {"price": r["price"], "change_pct": r.get("change_pct"), "currency": r["currency"],
                          "peak": r.get("peak"), "source": w.get("source", "Yahoo Finance")} for r in w.get("rows", [])}
