"""Reakcja rynku na wypowiedź: cena/wolumen przed publikacją i po 5 min, 15 min, 1 h, 1 dniu, tygodniu,
na tle sektora (ETF) i szerokiego rynku (SPY). Zbieżność w czasie nie dowodzi przyczynowości."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

log = logging.getLogger(__name__)
INTRADAY = {"5 min": timedelta(minutes=5), "15 min": timedelta(minutes=15), "1 h": timedelta(hours=1)}
DAILY = {"1 dzień": 1, "1 tydzień": 5}


def window_returns(bars, t0: datetime) -> dict:
    """bars: DataFrame z kolumnami Close, Volume i indeksem czasu (tz-aware), interwał 1 min.
    Cena 'przed' = ostatnie zamknięcie <= t0 (lub ostatnie przed pierwszym barem po t0)."""
    if bars is None or len(bars) == 0:
        return {}
    before = bars[bars.index <= t0]
    after_start = bars[bars.index > t0]
    if len(before) == 0 or len(after_start) == 0:
        return {}
    p0 = float(before["Close"].iloc[-1])
    first = after_start.index[0]
    # publikacja w trakcie sesji: okna liczone od chwili publikacji; poza sesją: od otwarcia
    start = t0 if first - t0 <= timedelta(minutes=2) else first
    out = {"przed": p0, "start_pomiaru": start.isoformat()}
    for label, dt in INTRADAY.items():
        w = bars[(bars.index > t0) & (bars.index <= start + dt)]
        if len(w) and bars.index[-1] >= start + dt:
            out[label] = {"zmiana_proc": (float(w["Close"].iloc[-1]) / p0 - 1) * 100, "wolumen": float(w["Volume"].sum())}
    return out


def daily_returns(daily, t0: datetime) -> dict:
    if daily is None or len(daily) == 0:
        return {}
    idx = [i for i, ts in enumerate(daily.index) if ts.date() < t0.date()]
    if not idx:
        return {}
    i0 = idx[-1]
    p0 = float(daily["Close"].iloc[i0])
    out = {}
    for label, n in DAILY.items():
        if i0 + n < len(daily):
            out[label] = {"zmiana_proc": (float(daily["Close"].iloc[i0 + n]) / p0 - 1) * 100}
    return out


def measure(ticker: str, sector: str, t0: datetime) -> dict:
    """Pomiar dla spółki, sektora i rynku. Ruch 'nadwyżkowy' = spółka minus rynek."""
    import yfinance as yf

    res = {}
    for role, t in (("spolka", ticker), ("sektor", sector), ("rynek", "SPY")):
        try:
            tk = yf.Ticker(t)
            intr = tk.history(start=(t0 - timedelta(days=1)).date(), end=(t0 + timedelta(days=2)).date(), interval="1m")
            day = tk.history(start=(t0 - timedelta(days=7)).date(), end=(t0 + timedelta(days=12)).date(), interval="1d")
            res[role] = {"ticker": t, **window_returns(intr, t0), **daily_returns(day, t0)}
        except Exception as exc:
            log.warning("Reakcja %s: %s", t, exc)
            res[role] = {"ticker": t, "blad": str(exc)[:100]}
    for label in list(INTRADAY) + list(DAILY):
        s, m = res.get("spolka", {}).get(label), res.get("rynek", {}).get(label)
        if s and m:
            res.setdefault("nadwyzka_vs_rynek", {})[label] = s["zmiana_proc"] - m["zmiana_proc"]
    res["kompletne"] = "1 tydzień" in res.get("spolka", {})
    res["uwaga"] = "Zbieżność w czasie nie dowodzi, że to wypowiedź spowodowała ruch ceny."
    return res


def snapshot_spread(ticker: str) -> dict:
    try:
        import yfinance as yf
        info = yf.Ticker(ticker).info
        bid, ask = info.get("bid"), info.get("ask")
        return {"bid": bid, "ask": ask, "spread_proc": (ask - bid) / ask * 100 if bid and ask else None,
                "uwaga": "spread zmierzony w chwili wykrycia wypowiedzi (historyczny spread niedostępny)"}
    except Exception:
        return {}
