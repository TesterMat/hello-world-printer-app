"""Widok 'Świat': spółki technologiczne z wielu krajów (lista w world.json).

Dane z Yahoo Finance: darmowe, opóźnione, w walucie lokalnej giełdy. Odświeżane co 30 minut.
Symbol, dla którego Yahoo nie zwróci danych, jest pomijany i trafia na listę 'missing'.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger(__name__)
REFRESH = timedelta(minutes=30)
SOURCE = "Yahoo Finance (dane opóźnione, waluta lokalna)"
CURRENCY = {"AS": "EUR", "DE": "EUR", "PA": "EUR", "HE": "EUR", "MI": "EUR", "ST": "SEK", "WA": "PLN", "L": "GBp",
            "TW": "TWD", "KS": "KRW", "T": "JPY", "HK": "HKD", "NS": "INR", "AX": "AUD", "JO": "ZAc", "TO": "CAD"}


def universe() -> list[dict]:
    return json.loads((Path(__file__).parent / "world.json").read_text(encoding="utf-8"))["companies"]


def tickers() -> set[str]:
    return {c["ticker"] for c in universe()}


def currency(ticker: str) -> str:
    return CURRENCY.get(ticker.rsplit(".", 1)[1], "USD") if "." in ticker else "USD"


def summarize(closes: list[tuple[str, float]]) -> dict | None:
    """closes: [(data, zamknięcie)] rosnąco. Zmiany: dzienna, miesiąc (21 sesji), kwartał (63), rok (252)
    oraz odległość od najwyższego zamknięcia z ostatnich 12 miesięcy."""
    if not closes:
        return None
    vals = [c for _, c in closes]
    price, peak = vals[-1], max(vals[-252:])

    def chg(back: int) -> float | None:
        return (price / vals[-1 - back] - 1) * 100 if len(vals) > back and vals[-1 - back] else None
    return {"price": price, "as_of": closes[-1][0], "change_pct": chg(1), "change_1m": chg(21), "change_3m": chg(63),
            "change_1y": chg(252), "peak": peak, "from_peak": (price / peak - 1) * 100 if peak else None}


def chart_name(ticker: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ".-" else "_" for ch in ticker) + ".json"


def write_chart(chart_dir: Path, c: dict, candles: list[list], now: datetime, source: str) -> None:
    chart_dir.mkdir(parents=True, exist_ok=True)
    doc = {"ticker": c["ticker"], "name": c["name"], "currency": currency(c["ticker"]), "source": source,
           "updated": now.isoformat(), "candles": candles}
    tmp = chart_dir / (chart_name(c["ticker"]) + ".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, chart_dir / chart_name(c["ticker"]))


def fetch() -> tuple[list[dict], list[str], dict]:
    """Zwraca (wiersze, brakujące symbole, świece {ticker: [[data, o, h, l, c, wolumen], ...]})."""
    import yfinance as yf

    uni = universe()
    data = yf.download([c["ticker"] for c in uni], period="2y", interval="1d", progress=False,
                       auto_adjust=False, group_by="ticker", threads=True)
    rows, missing, candles = [], [], {}
    for c in uni:
        try:
            df = data[c["ticker"]].dropna(subset=["Close"])
            cs = [[str(i.date()), round(float(r["Open"]), 4), round(float(r["High"]), 4), round(float(r["Low"]), 4),
                   round(float(r["Close"]), 4), int(r["Volume"]) if r["Volume"] == r["Volume"] else 0]
                  for i, r in df.iterrows()]
            summary = summarize([(x[0], x[4]) for x in cs])
        except Exception:
            cs, summary = [], None
        if summary:
            rows.append({**c, **summary, "currency": currency(c["ticker"])})
            candles[c["ticker"]] = cs
        else:
            missing.append(c["ticker"])
    return rows, missing, candles


def update(now: datetime, state: dict, fetcher=fetch, chart_dir: Path | None = None) -> None:
    """Odświeża state['world'] najwyżej raz na 30 minut; przy błędzie zostawia poprzednie dane."""
    w = state.get("world") or {}
    try:
        if w.get("rows") and now - datetime.fromisoformat(w["updated"]) < REFRESH:
            return
    except (KeyError, ValueError):
        pass
    try:
        rows, missing, candles = fetcher()
    except Exception as exc:
        log.warning("Widok Świat: pobranie nieudane: %s", exc)
        return
    if missing:
        log.warning("Widok Świat: brak danych dla %s", ", ".join(missing))
    if rows:
        state["world"] = {"updated": now.isoformat(), "rows": rows, "missing": missing, "source": SOURCE}
        if chart_dir:
            for r in rows:
                try:
                    write_chart(chart_dir, r, candles.get(r["ticker"], []), now, SOURCE)
                except OSError as exc:
                    log.warning("Wykres %s: %s", r["ticker"], exc)


def digest(state: dict) -> dict:
    """Skrót dla odprawy: średnie zmiany sektorów, największe ruchy dnia, zwroty funduszy."""
    rows = [r for r in (state.get("world") or {}).get("rows", []) if r.get("change_pct") is not None]
    stocks = [r for r in rows if r.get("type") != "etf"]
    if not stocks:
        return {}
    sectors: dict = {}
    for r in stocks:
        sectors.setdefault(r["sector"], []).append(r["change_pct"])

    def brief(r: dict) -> dict:
        return {"ticker": r["ticker"], "nazwa": r["name"], "kraj": r["country"], "sektor": r["sector"],
                "zmiana_dzien_proc": round(r["change_pct"], 1),
                "od_szczytu_12m_proc": round(r["from_peak"], 0) if r.get("from_peak") is not None else None}
    by = sorted(stocks, key=lambda r: r["change_pct"])
    return {"sektory_srednia_zmiana_dzien_proc": {k: round(sum(v) / len(v), 2) for k, v in sectors.items()},
            "najwieksze_spadki": [brief(r) for r in by[:6]], "najwieksze_wzrosty": [brief(r) for r in by[::-1][:6]],
            "fundusze_etf": [{"ticker": r["ticker"], "nazwa": r["name"], "temat": r.get("theme"),
                              "zmiana_1m_proc": r.get("change_1m") and round(r["change_1m"], 1),
                              "zmiana_1r_proc": r.get("change_1y") and round(r["change_1y"], 1)}
                             for r in rows if r.get("type") == "etf"],
            "uwaga": "Dane opóźnione, waluty lokalne; średnie proste, nie ważone kapitalizacją."}


def quotes(state: dict) -> dict:
    """Notowania w formacie planu kupna (do alertów /kup dla spółek spoza USA)."""
    w = state.get("world") or {}
    return {r["ticker"]: {"price": r["price"], "change_pct": r.get("change_pct"), "currency": r["currency"],
                          "peak": r.get("peak"), "source": w.get("source", "Yahoo Finance")} for r in w.get("rows", [])}


def stock_tickers() -> list[str]:
    """Spółki (bez funduszy) - do kalendarza wyników."""
    return [c["ticker"] for c in universe() if c.get("type") != "etf"]
