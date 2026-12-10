"""Notowania (yfinance) i oficjalne stopy procentowe (FRED CSV)."""
from __future__ import annotations

import csv
import io
import logging
import urllib.request

from . import config, providers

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
        data = None
    for ticker, (group, name) in all_tickers.items():
        if data is None:
            break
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
                "as_of": str(closes.index[-1].date()),
                "source": "Yahoo Finance (dane opóźnione)",
            }
        except Exception as exc:
            log.warning("Brak danych dla %s: %s", ticker, exc)
    # Dostawca z kluczem (Alpaca / Twelve Data) nadpisuje opóźnione ceny akcji z USA.
    for ticker, q in providers.quotes(list(all_tickers)).items():
        group, name = all_tickers[ticker]
        prev = q["prev_close"] or (out.get(ticker) or {}).get("prev_close")
        out[ticker] = {"group": group, "name": name, "price": q["price"], "prev_close": prev,
                       "change_pct": (q["price"] / prev - 1) * 100 if prev else None,
                       "as_of": q["as_of"], "source": q["source"]}
    return out


YOY_SERIES = {"CPIAUCSL", "PPIFIS"}  # pokazujemy zmianę r/r w %, nie poziom indeksu


def _fred_values(text: str) -> list[tuple[str, float]]:
    vals = []
    for r in list(csv.reader(io.StringIO(text)))[1:]:
        if len(r) >= 2 and r[1] not in ("", "."):
            try:
                vals.append((r[0], float(r[1])))
            except ValueError:
                pass
    return vals


def parse_fred_csv(text: str, yoy: bool = False) -> tuple[str, float, float | None] | None:
    """Ostatnia i poprzednia wartość z CSV FRED: (data, wartość, poprzednia).
    yoy=True: zmiana rok do roku w % (dla serii miesięcznych)."""
    vals = _fred_values(text)
    if yoy:
        vals = [(vals[i][0], (vals[i][1] / vals[i - 12][1] - 1) * 100) for i in range(12, len(vals))]
    if not vals:
        return None
    date, val = vals[-1]
    prev = vals[-2][1] if len(vals) > 1 else None
    return date, val, prev


def fetch_rates() -> dict[str, dict]:
    out = {}
    for sid, name in config.FRED_SERIES.items():
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2024-01-01"
        try:
            with urllib.request.urlopen(url, timeout=20) as resp:
                parsed = parse_fred_csv(resp.read().decode(), yoy=sid in YOY_SERIES)
            if parsed:
                date, val, prev = parsed
                label = name + (" r/r (%)" if sid in YOY_SERIES else "")
                out[sid] = {"name": label, "date": date, "value": val, "prev": prev, "source": "FRED",
                            "url": f"https://fred.stlouisfed.org/series/{sid}"}
        except Exception as exc:
            log.warning("FRED %s nieudane: %s", sid, exc)
    return out
