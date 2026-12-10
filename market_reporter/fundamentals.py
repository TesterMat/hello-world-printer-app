"""Dane fundamentalne (yfinance) i reverse DCF: jaki wzrost jest 'zaszyty' w cenie."""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)

FIELDS = {
    "currentPrice": "price", "preMarketPrice": "pre_market", "postMarketPrice": "post_market",
    "bid": "bid", "ask": "ask", "volume": "volume", "averageVolume": "avg_volume",
    "marketCap": "market_cap", "enterpriseValue": "enterprise_value",
    "sharesOutstanding": "shares", "floatShares": "float_shares",
    "totalRevenue": "revenue", "revenueGrowth": "revenue_growth",
    "grossMargins": "gross_margin", "operatingMargins": "operating_margin", "profitMargins": "net_margin",
    "netIncomeToCommon": "net_income", "freeCashflow": "fcf", "operatingCashflow": "ocf",
    "totalCash": "cash", "totalDebt": "debt", "returnOnEquity": "roe",
    "trailingPE": "pe", "forwardPE": "forward_pe",
    "enterpriseToRevenue": "ev_revenue", "enterpriseToEbitda": "ev_ebitda",
    "recommendationKey": "analyst_rating", "numberOfAnalystOpinions": "analysts",
    "targetMeanPrice": "target_mean", "heldPercentInstitutions": "inst_pct",
    "heldPercentInsiders": "insider_pct", "longName": "long_name", "exchange": "yahoo_exchange",
}


def dcf_value(base: float, growth: float, years: int = 10, r: float = 0.10, tg: float = 0.03) -> float:
    """Wartość bieżąca przepływów: base rośnie o growth przez 'years' lat, potem tg; dyskonto r."""
    pv, cf = 0.0, base
    for t in range(1, years + 1):
        cf *= 1 + growth
        pv += cf / (1 + r) ** t
    tv = cf * (1 + tg) / (r - tg)
    return pv + tv / (1 + r) ** years


def reverse_dcf(ev: float, base: float, years: int = 10, r: float = 0.10, tg: float = 0.03) -> float | None:
    """Roczne tempo wzrostu przepływów, przy którym DCF = aktualna wartość przedsiębiorstwa (EV)."""
    if not ev or not base or base <= 0 or ev <= 0:
        return None
    lo, hi = -0.5, 3.0
    if dcf_value(base, hi, years, r, tg) < ev:
        return None
    for _ in range(100):
        mid = (lo + hi) / 2
        if dcf_value(base, mid, years, r, tg) < ev:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def fetch(ticker: str) -> dict:
    import yfinance as yf

    try:
        info = yf.Ticker(ticker).info or {}
    except Exception as exc:
        log.warning("yfinance info %s: %s", ticker, exc)
        return {"available": False, "status": "Brak zweryfikowanych danych"}
    out = {v: info.get(k) for k, v in FIELDS.items()}
    out["available"] = any(out.get(k) is not None for k in ("price", "market_cap", "revenue"))
    out["source"] = "Yahoo Finance (agregator, dane opóźnione - weryfikuj w raportach SEC)"
    if out.get("bid") and out.get("ask") and out["ask"] > 0:
        out["spread_pct"] = (out["ask"] - out["bid"]) / out["ask"] * 100
    ev = out.get("enterprise_value") or (
        (out.get("market_cap") or 0) + (out.get("debt") or 0) - (out.get("cash") or 0))
    out["reverse_dcf"] = {
        "zalozenia": {"stopa_dyskontowa": 0.10, "wzrost_terminalny": 0.03, "lata": 10},
        "wzrost_fcf_w_cenie": reverse_dcf(ev, out.get("fcf") or 0),
        "wzrost_przychodow_przy_marzy_fcf_25proc": reverse_dcf(ev, (out.get("revenue") or 0) * 0.25),
    }
    return out


def history(ticker: str, period: str = "1y") -> list[dict]:
    """Tygodniowe ceny zamknięcia (do wykresu cena vs wartość). Pusta lista, gdy brak danych."""
    from . import providers

    rows = providers.weekly(ticker)
    if rows:
        return rows
    import yfinance as yf

    try:
        h = yf.Ticker(ticker).history(period=period, interval="1wk", auto_adjust=False)
    except Exception as exc:
        log.warning("yfinance history %s: %s", ticker, exc)
        return []
    return [{"d": idx.strftime("%Y-%m-%d"), "c": round(float(row["Close"]), 4)}
            for idx, row in h.iterrows() if row["Close"] == row["Close"]]
