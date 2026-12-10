"""Ceny na żywo: co sekundę jedno zapytanie o wszystkie obserwowane akcje (60 zapytań na minutę).

Wymaga kluczy Alpaca w .env (darmowy plan: 200 zapytań/min, ceny z giełdy IEX).
Zapisuje data/live.json dla panelu i sprawdza Twoje poziomy kupna przy każdym odczycie.
Poza godzinami sesji w USA nowych transakcji nie ma, więc cena stoi w miejscu.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import config, llm, plan, price_alerts, providers

log = logging.getLogger(__name__)
MAX_POINTS = 900  # 15 minut przy odczycie co sekundę


def interval() -> float:
    try:
        return max(1.0, float(os.environ.get("LIVE_INTERVAL_SEC", "1")))
    except ValueError:
        return 1.0


def enabled() -> bool:
    return providers.active() == "alpaca" and os.environ.get("LIVE", "1") != "0"


def chart_tickers() -> list[str]:
    """Spółki, dla których trzymamy wykres: obserwowane i te z planu kupna."""
    want = [c["ticker"] for c in config.WATCHLIST] + [lv["ticker"] for lv in plan.load()]
    return providers.supported(dict.fromkeys(want))


def tick(now: datetime, quotes: dict, series: dict, charts: list[str]) -> dict:
    """Dopisuje odczyt do serii i zwraca treść live.json."""
    ts = int(now.timestamp())
    out = {}
    for t, q in quotes.items():
        prev = q.get("prev_close")
        row = {"price": q["price"], "prev_close": prev, "as_of": q.get("as_of"),
               "change_pct": (q["price"] / prev - 1) * 100 if prev else None}
        if t in charts:
            pts = series.setdefault(t, [])
            pts.append([ts, q["price"]])
            del pts[:-MAX_POINTS]
            row["points"] = pts
        out[t] = row
    return {"updated": now.isoformat(), "interval": interval(), "source": "Alpaca (IEX)", "tickers": out}


def write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def merged_quotes(live: dict, state: dict) -> dict:
    """Ceny na żywo nałożone na ostatnie notowania z cyklu (kurs USD/PLN, nazwy)."""
    base = dict(state.get("last_quotes") or {})
    for t, q in live.items():
        prev = q.get("prev_close") or (base.get(t) or {}).get("prev_close")
        base[t] = {**(base.get(t) or {}), **q, "prev_close": prev,
                   "change_pct": (q["price"] / prev - 1) * 100 if prev else None}
    return base


def outbox_link(subject: str) -> str | None:
    from . import outbox
    parts = subject.split()
    return outbox.link(ticker=parts[2]) if subject.startswith("Poziom kupna:") and len(parts) > 2 else outbox.link("alerty")


def run(out_path: Path, get_state, deliver, stop: threading.Event | None = None,
        fetch=providers.quotes, sleep=time.sleep, clock=lambda: datetime.now(timezone.utc),
        max_ticks: int | None = None) -> None:
    all_tickers = providers.supported(t for g in config.TICKERS.values() for t in g)
    series: dict = {}
    session: list = [0.0, None]
    fails, n = 0, 0
    while not (stop and stop.is_set()) and (max_ticks is None or n < max_ticks):
        n += 1
        started = time.monotonic()
        now = clock()
        try:
            tickers = list(dict.fromkeys(all_tickers + chart_tickers()))
            quotes = fetch(tickers)
            if not quotes:
                raise RuntimeError("brak odpowiedzi dostawcy")
            write(out_path, tick(now, quotes, series, chart_tickers()))
            state = get_state()
            merged = merged_quotes(quotes, state)
            for subject, text in plan.check_levels(now, merged, state):
                deliver(subject, text, link=outbox_link(subject))
            if now.timestamp() - session[0] > 600:
                from .cycle import us_session
                session[:] = [now.timestamp(), us_session(now)]
            for a in price_alerts.check(now, merged, state, out_path.parent / "charts", session[1], ai=llm.available()):
                deliver(a["subject"], a["text"], priority=a["priority"], link=a["link"])
            if fails >= 30:
                log.info("Ceny na żywo znów działają.")
            fails = 0
        except Exception as exc:
            fails += 1
            if fails in (1, 30) or fails % 300 == 0:
                log.warning("Ceny na żywo: %s (nieudanych z rzędu: %d)", exc, fails)
        # po serii błędów zwalniamy, żeby nie zużywać limitu zapytań
        sleep(max(0.0, (interval() if fails < 5 else 15.0) - (time.monotonic() - started)))


def start(out_path: Path, get_state, deliver) -> threading.Thread:
    th = threading.Thread(target=run, args=(out_path, get_state, deliver), daemon=True, name="live")
    th.start()
    log.info("Ceny na żywo: odczyt co %.0f s (%s).", interval(), out_path)
    return th
