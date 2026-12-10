"""Opcjonalni dostawcy notowań i świec, włączani kluczem w .env.

XTB wyłączyło publiczne API 14.03.2025 - nie da się do niego podłączyć.
Obsługiwane zamiast tego (same dane rynkowe, bez logowania do rachunku maklerskiego):
  * Alpaca Market Data  - ALPACA_KEY_ID + ALPACA_SECRET_KEY (feed IEX, czas rzeczywisty)
  * Twelve Data         - TWELVEDATA_API_KEY (limit darmowego planu: 800 zapytań/dobę)
Bez klucza agent korzysta z Yahoo Finance (dane opóźnione).
Dostawcy obsługują tylko zwykłe akcje/ETF z USA; indeksy, kontrakty i waluty zostają w Yahoo.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

log = logging.getLogger(__name__)

US_SYMBOL = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")
TWELVE_DAILY_BUDGET = 700  # zapas względem limitu 800/dobę
_cache: dict = {"at": 0.0, "quotes": {}}


def active() -> str | None:
    if os.environ.get("ALPACA_KEY_ID") and os.environ.get("ALPACA_SECRET_KEY"):
        return "alpaca"
    if os.environ.get("TWELVEDATA_API_KEY"):
        return "twelvedata"
    return None


def supported(tickers) -> list[str]:
    return [t for t in tickers if US_SYMBOL.match(t)]


def _get(url: str, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _alpaca_headers() -> dict:
    return {"APCA-API-KEY-ID": os.environ["ALPACA_KEY_ID"],
            "APCA-API-SECRET-KEY": os.environ["ALPACA_SECRET_KEY"]}


def _num(v) -> float | None:
    try:
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


# --- Alpaca -----------------------------------------------------------------

def parse_alpaca_snapshots(data: dict) -> dict[str, dict]:
    out = {}
    for sym, snap in (data or {}).items():
        if not isinstance(snap, dict):
            continue
        trade = snap.get("latestTrade") or {}
        price = _num(trade.get("p")) or _num((snap.get("dailyBar") or {}).get("c"))
        if not price:
            continue
        out[sym] = {"price": price,
                    "prev_close": _num((snap.get("prevDailyBar") or {}).get("c")),
                    "as_of": str(trade.get("t") or (snap.get("dailyBar") or {}).get("t") or ""),
                    "source": "Alpaca (IEX, czas rzeczywisty)"}
    return out


def parse_alpaca_bars(data: dict, ticker: str) -> list[dict]:
    bars = ((data or {}).get("bars") or {}).get(ticker) or []
    return [{"d": str(b["t"])[:10], "c": round(float(b["c"]), 4)}
            for b in bars if _num(b.get("c")) and b.get("t")]


def _alpaca_quotes(tickers, get) -> dict:
    q = urllib.parse.urlencode({"symbols": ",".join(tickers), "feed": "iex"})
    return parse_alpaca_snapshots(get(f"https://data.alpaca.markets/v2/stocks/snapshots?{q}", _alpaca_headers()))


def _alpaca_weekly(ticker, get, now) -> list[dict]:
    q = urllib.parse.urlencode({"symbols": ticker, "timeframe": "1Week", "feed": "iex",
                                "start": (now - timedelta(days=372)).strftime("%Y-%m-%d"),
                                "adjustment": "split", "limit": 1000})
    return parse_alpaca_bars(get(f"https://data.alpaca.markets/v2/stocks/bars?{q}", _alpaca_headers()), ticker)


# --- Twelve Data ------------------------------------------------------------

def parse_twelve_quotes(data: dict, tickers: list[str]) -> dict[str, dict]:
    if not isinstance(data, dict):
        return {}
    if "symbol" in data:  # odpowiedź dla jednego symbolu nie jest zagnieżdżona
        data = {data["symbol"]: data}
    out = {}
    for sym in tickers:
        row = data.get(sym)
        if not isinstance(row, dict) or row.get("status") == "error":
            continue
        price = _num(row.get("close"))
        if not price:
            continue
        out[sym] = {"price": price, "prev_close": _num(row.get("previous_close")),
                    "as_of": str(row.get("datetime") or ""), "source": "Twelve Data"}
    return out


def parse_twelve_series(data: dict) -> list[dict]:
    if not isinstance(data, dict) or data.get("status") == "error":
        return []
    rows = [{"d": str(v["datetime"])[:10], "c": round(float(v["close"]), 4)}
            for v in data.get("values") or [] if _num(v.get("close")) and v.get("datetime")]
    return sorted(rows, key=lambda r: r["d"])


def _twelve_quotes(tickers, get) -> dict:
    # Każdy symbol kosztuje jedno zapytanie z limitu, więc odświeżamy tylko tak często,
    # żeby zmieścić się w dobowym budżecie; pomiędzy zwracamy ostatni odczyt.
    min_gap = len(tickers) * 86400 / TWELVE_DAILY_BUDGET
    if _cache["quotes"] and time.time() - _cache["at"] < min_gap:
        return _cache["quotes"]
    out = {}
    for i in range(0, len(tickers), 8):  # 8 zapytań na minutę w darmowym planie
        if i:
            time.sleep(61)
        chunk = tickers[i:i + 8]
        q = urllib.parse.urlencode({"symbol": ",".join(chunk), "apikey": os.environ["TWELVEDATA_API_KEY"]})
        out.update(parse_twelve_quotes(get(f"https://api.twelvedata.com/quote?{q}"), chunk))
    if out:
        _cache.update(at=time.time(), quotes=out)
    return out


def _twelve_weekly(ticker, get) -> list[dict]:
    q = urllib.parse.urlencode({"symbol": ticker, "interval": "1week", "outputsize": 53,
                                "apikey": os.environ["TWELVEDATA_API_KEY"]})
    return parse_twelve_series(get(f"https://api.twelvedata.com/time_series?{q}"))


# --- wspólne wejście --------------------------------------------------------

def quotes(tickers, get=_get) -> dict[str, dict]:
    """{ticker: {price, prev_close, as_of, source}} od aktywnego dostawcy; {} gdy brak klucza lub błąd."""
    name, syms = active(), supported(tickers)
    if not name or not syms:
        return {}
    try:
        return _alpaca_quotes(syms, get) if name == "alpaca" else _twelve_quotes(syms, get)
    except Exception as exc:
        log.warning("Dostawca notowań %s nieudany (zostaje Yahoo): %s", name, exc)
        return {}


def weekly(ticker: str, get=_get, now: datetime | None = None) -> list[dict]:
    """Tygodniowe zamknięcia z ostatniego roku; [] gdy brak klucza, symbolu lub błąd."""
    name = active()
    if not name or not US_SYMBOL.match(ticker):
        return []
    try:
        if name == "alpaca":
            return _alpaca_weekly(ticker, get, now or datetime.now(timezone.utc))
        return _twelve_weekly(ticker, get)
    except Exception as exc:
        log.warning("Świece %s z %s nieudane (zostaje Yahoo): %s", ticker, name, exc)
        return []
