"""Notowania (yfinance) i oficjalne stopy procentowe (FRED CSV)."""
from __future__ import annotations

import csv
import io
import logging
import urllib.request

from . import config

log = logging.getLogger(__name__)


def fetch_quotes() -> dict[str, dict]:
    """Zwraca {ticker: {name, group, price, prev_close, change_pct}}."""
    import yfinance as yf

    all_tickers = {t: (g, n) for g, d in config.TICKERS.items() for t, n in d.items()}
    out: dict[str, dict] = {}
    try:
        data = yf.download(list(all_tickers), period="5d", interval="1d",
                           progress=False, auto_adjust=False, group_by="ticker",
                           threads=True)
    except Exception as exc:
        log.warning("yfinance download nieudany: %s", exc)
        return out
    for ticker, (group, name) in all_tickers.items():
        try:
            closes = data[ticker]["Close"].dropna()
            if len(closes) == 0:
                continue
            price = float(closes.iloc[-1])
            prev = float(closes.iloc[-2]) if len(closes) > 1 else None
            out[ticker] = {
                "group": group,
                "name": name,
                "price": price,
                "prev_close": prev,
                "change_pct": (price / prev - 1) * 100 if prev else None,
            }
        except Exception as exc:
            log.warning("Brak danych dla %s: %s", ticker, exc)
    return out


def parse_fred_csv(text: str) -> tuple[str, float, float | None] | None:
    """Ostatnia i poprzednia wartość z CSV FRED: (data, wartość, poprzednia)."""
    rows = [r for r in csv.reader(io.StringIO(text))][1:]
    vals = []
    for r in rows:
        if len(r) >= 2 and r[1] not in ("", "."):
            try:
                vals.append((r[0], float(r[1])))
            except ValueError:
                pass
    if not vals:
        return None
    date, val = vals[-1]
    prev = vals[-2][1] if len(vals) > 1 else None
    return date, val, prev


def fetch_rates() -> dict[str, dict]:
    out = {}
    for sid, name in config.FRED_SERIES.items():
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2025-01-01"
        try:
            with urllib.request.urlopen(url, timeout=20) as resp:
                parsed = parse_fred_csv(resp.read().decode())
            if parsed:
                date, val, prev = parsed
                out[sid] = {"name": name, "date": date, "value": val, "prev": prev}
        except Exception as exc:
            log.warning("FRED %s nieudane: %s", sid, exc)
    return out
