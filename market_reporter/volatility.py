"""Zmienność spółek technologicznych: zakresy dzienne, statystyki, powtarzające się zakresy, płynność,
zmiana zachowania, test historyczny i dzienny ranking sytuacji do analizy.

Wszystko liczone z dziennych świec (data, otwarcie, maksimum, minimum, zamknięcie, wolumen) pobranych przez agenta.
Amplituda dzienna = (maksimum - minimum) / minimum. To nie jest stopa zwrotu osiągalna dla inwestora:
nikt nie kupuje dokładnie w minimum i nie sprzedaje dokładnie w maksimum.
Czego tu nie ma, bo źródło tego nie podaje: spread, free float, zawieszenia handlu. Pola te mają wartość None.
"""
from __future__ import annotations

import json
import logging
import math
import os
import statistics
from datetime import datetime, timedelta
from pathlib import Path

from . import config, outbox, plan, world
from .radar import valuation

log = logging.getLogger(__name__)
WINDOWS = (1, 3, 5, 10, 20, 30, 60, 90, 180, 365)   # jednostka: SESJE giełdowe, nie dni kalendarzowe
BAND_WINDOW, BAND_MARGIN = 120, 0.05
HEAT_SESSIONS = 30
BIG_MOVES = (3.0, 5.0)
ASSUMED_COST_PCT = 0.5      # założony łączny koszt kupna i sprzedaży w teście historycznym (prowizje, spread, poślizg)
MIN_TURNOVER = 5e6          # poniżej takiego średniego dziennego obrotu (w walucie instrumentu) płynność uznajemy za niską
REFRESH = timedelta(hours=6)
D, O, H, L, C, V = range(6)


def _ok(candles: list[list]) -> list[list]:
    return [c for c in candles if len(c) >= 6 and all(isinstance(c[i], (int, float)) and c[i] > 0 for i in (O, H, L, C))]


def amplitude(c: list) -> float:
    return (c[H] - c[L]) / c[L] * 100


def _pctl(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = (len(s) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def max_drawdown(closes: list[float]) -> float:
    """Największy spadek od wcześniejszego maksimum, w procentach (liczba ujemna lub 0)."""
    peak, worst = closes[0], 0.0
    for c in closes:
        peak = max(peak, c)
        worst = min(worst, (c / peak - 1) * 100)
    return worst


def sessions(candles: list[list], n: int = HEAT_SESSIONS) -> list[dict]:
    """Dane każdej z ostatnich n sesji (moduł: zakres dzienny)."""
    cs = _ok(candles)
    out = []
    for i in range(max(1, len(cs) - n), len(cs)):
        c, prev = cs[i], cs[i - 1]
        peak = max(x[H] for x in cs[max(0, i - 251):i + 1])
        out.append({"date": str(c[D])[:10], "open": c[O], "high": c[H], "low": c[L], "close": c[C],
                    "range": round(c[H] - c[L], 4), "amplitude": round(amplitude(c), 2),
                    "change": round((c[C] / prev[C] - 1) * 100, 2), "gap": round((c[O] / prev[C] - 1) * 100, 2),
                    "from_peak": round((c[C] / peak - 1) * 100, 2), "volume": c[V],
                    "turnover": round(c[C] * c[V]) if c[V] else None, "spread": None})
    return out


def stats(candles: list[list], n: int) -> dict | None:
    """Statystyki z ostatnich n sesji. Amplituda (zakres w ciągu dnia) i zmienność stóp zwrotu to dwie różne miary."""
    cs = _ok(candles)
    if len(cs) < n + 1:
        return None
    win = cs[-n:]
    amps = [amplitude(c) for c in win]
    rets = [(cs[i][C] / cs[i - 1][C] - 1) * 100 for i in range(len(cs) - n, len(cs))]
    sd = statistics.pstdev(rets) if n >= 5 else None
    return {"sessions": n, "from": str(win[0][D])[:10], "to": str(win[-1][D])[:10],
            "amp_mean": round(statistics.fmean(amps), 2), "amp_median": round(statistics.median(amps), 2),
            "amp_p10": round(_pctl(amps, 10), 2), "amp_p90": round(_pctl(amps, 90), 2),
            "ret_std": round(sd, 2) if sd is not None else None,
            "ret_std_annual": round(sd * math.sqrt(252), 1) if sd is not None else None,
            "big_moves": {f"{b:g}": sum(1 for r in rets if abs(r) >= b) for b in BIG_MOVES},
            "change": round((win[-1][C] / cs[-n - 1][C] - 1) * 100, 2),
            "low": min(c[L] for c in win), "high": max(c[H] for c in win),
            "max_drawdown": round(max_drawdown([cs[-n - 1][C]] + [c[C] for c in win]), 2)}


def band_bounds(closes: list[float]) -> tuple[float, float]:
    return _pctl(closes, 20), _pctl(closes, 80)


def band(candles: list[list], n: int = BAND_WINDOW, bounds: tuple[float, float] | None = None) -> dict | None:
    """Powtarzający się zakres: dolna i górna granica to 20. i 80. percentyl zamknięć z ostatnich n sesji
    (albo granice podane przez użytkownika). Liczymy przejścia od jednej granicy do drugiej, wybicia i nieudane powroty.
    Opis przeszłości - nie obietnica, że zakres się utrzyma."""
    cs = _ok(candles)[-n:]
    if len(cs) < 40:
        return None
    lo, hi = bounds or band_bounds([c[C] for c in cs])
    if not lo or not hi or hi / lo < 1.03:
        return None
    side, since, trips, durations, failed, breakouts, out = None, 0, 0, [], 0, 0, False
    for i, c in enumerate(cs):
        broke = c[C] > hi * (1 + BAND_MARGIN) or c[C] < lo * (1 - BAND_MARGIN)
        if broke and not out:
            breakouts += 1
            if (side == "lo" and c[C] < lo) or (side == "hi" and c[C] > hi):
                failed += 1          # dotknął granicy i zamiast wrócić, wybił się dalej w tę samą stronę
            side = None
        out = broke
        touch = "lo" if c[L] <= lo else "hi" if c[H] >= hi else None
        if touch and not broke:
            if side and touch != side:
                trips += 1
                durations.append(i - since)
            if touch != side:
                side, since = touch, i
    last = cs[-10:]
    left = all(c[C] > hi * (1 + BAND_MARGIN) for c in last) or all(c[C] < lo * (1 - BAND_MARGIN) for c in last)
    price = cs[-1][C]
    return {"sessions": len(cs), "from": str(cs[0][D])[:10], "to": str(cs[-1][D])[:10], "low": round(lo, 4), "high": round(hi, 4),
            "width": round((hi / lo - 1) * 100, 1), "returns": trips,
            "return_sessions_median": statistics.median(durations) if durations else None,
            "breakouts": breakouts, "failed_returns": failed, "left": left,
            "position": "poniżej zakresu" if price < lo else "powyżej zakresu" if price > hi else "w zakresie",
            "method": "granice = 20. i 80. percentyl cen zamknięcia" if not bounds else "granice podane ręcznie"}


def liquidity(candles: list[list]) -> dict:
    """Czy da się realnie handlować: obrót, dni bez handlu, luki cenowe. Spreadu i free floatu źródło nie podaje."""
    cs = _ok(candles)
    last = cs[-20:]
    turn = [c[C] * c[V] for c in last if c[V]]
    gaps = [abs(cs[i][O] / cs[i - 1][C] - 1) * 100 for i in range(max(1, len(cs) - 250), len(cs))]
    avg = statistics.fmean(turn) if turn else None
    long_turn = [c[C] * c[V] for c in cs[-250:] if c[V]]
    long_avg = statistics.fmean(long_turn) if long_turn else None
    level = "brak danych" if avg is None else "niska" if avg < MIN_TURNOVER else "średnia" if avg < 10 * MIN_TURNOVER else "wysoka"
    return {"turnover_avg20": round(avg) if avg else None, "turnover_avg250": round(long_avg) if long_avg else None,
            "turnover_ratio": round(avg / long_avg, 2) if avg and long_avg else None,
            "zero_volume_days20": sum(1 for c in last if not c[V]), "gap_avg": round(statistics.fmean(gaps), 2) if gaps else None,
            "gap_max": round(max(gaps), 2) if gaps else None, "level": level,
            "spread": None, "free_float": None, "halts": None,
            "note": "Spread, free float i zawieszenia handlu: brak w źródle - sprawdź u brokera przed zleceniem."}


def regime(candles: list[list], b: dict | None, liq: dict) -> list[str]:
    """Sygnały, że dotychczasowe zachowanie kursu może nie być już reprezentatywne."""
    cs = _ok(candles)
    flags = []
    if len(cs) >= 120:
        recent = statistics.fmean(amplitude(c) for c in cs[-20:])
        base = statistics.median(amplitude(c) for c in cs[-250:-20])
        if base and recent / base >= 1.8:
            flags.append(f"Amplituda z ostatnich 20 sesji ({recent:.1f}%) jest {recent / base:.1f} razy większa niż typowa z roku ({base:.1f}%).")
        elif base and recent / base <= 0.5:
            flags.append(f"Amplituda z ostatnich 20 sesji ({recent:.1f}%) spadła do {recent / base:.1f} typowej z roku ({base:.1f}%).")
    r = liq.get("turnover_ratio")
    if r and (r >= 2 or r <= 0.5):
        flags.append(f"Obrót z ostatnich 20 sesji to {r:.1f} średniej rocznej - zmieniła się płynność.")
    if b and b["left"]:
        flags.append(f"Kurs od co najmniej 10 sesji jest {b['position']} {b['low']:.2f}-{b['high']:.2f} - stary zakres może już nie obowiązywać.")
    if b and b["failed_returns"]:
        flags.append(f"W badanym okresie {b['failed_returns']} raz(y) kurs po dotknięciu granicy wybił się dalej zamiast wrócić.")
    return flags


def backtest(candles: list[list], cost_pct: float = ASSUMED_COST_PCT, lookback: int = BAND_WINDOW, max_hold: int = 60) -> dict | None:
    """Test hipotezy "kup przy dolnej granicy zakresu, sprzedaj przy górnej" bez zaglądania w przyszłość:
    granice na dzień t liczone tylko z wcześniejszych sesji, zakup i sprzedaż po cenie otwarcia NASTĘPNEJ sesji,
    koszt odjęty od każdej transakcji. Nieudane próby (wybicie w dół o 10% lub brak powrotu w 60 sesji) są liczone."""
    cs = _ok(candles)[-(lookback + 750):]
    if len(cs) < lookback + 60:
        return None
    results, i = [], lookback
    while i < len(cs) - 1:
        lo, hi = band_bounds([c[C] for c in cs[i - lookback:i]])
        if hi / lo < 1.03 or cs[i][C] > lo:
            i += 1
            continue
        entry, j, outcome = cs[i + 1][O], i + 1, "otwarta"
        while j < len(cs) - 1:
            if cs[j][C] >= hi:
                outcome = "powrót do górnej granicy"
            elif cs[j][C] < lo * 0.9:
                outcome = "wybicie w dół"
            elif j - i >= max_hold:
                outcome = "brak powrotu w terminie"
            if outcome != "otwarta":
                break
            j += 1
        if outcome == "otwarta":
            break                      # ostatnia próba jeszcze trwa - nie zaliczamy jej do żadnego wyniku
        exit_price = cs[j + 1][O]
        results.append({"ret": (exit_price / entry - 1) * 100 - cost_pct, "ok": outcome == "powrót do górnej granicy", "days": j - i,
                        "dd": (min(c[L] for c in cs[i + 1:j + 1]) / entry - 1) * 100})
        i = j + 1
    if not results:
        return {"trials": 0, "from": str(cs[lookback][D])[:10], "to": str(cs[-1][D])[:10], "cost_pct": cost_pct}
    rets = [r["ret"] for r in results]
    return {"trials": len(results), "successes": sum(r["ok"] for r in results), "from": str(cs[lookback][D])[:10],
            "to": str(cs[-1][D])[:10], "cost_pct": cost_pct, "ret_median": round(statistics.median(rets), 2),
            "ret_mean": round(statistics.fmean(rets), 2), "ret_worst": round(min(rets), 2), "ret_best": round(max(rets), 2),
            "hold_median": statistics.median(r["days"] for r in results),
            "ret_sd": round(statistics.pstdev(rets), 2), "dd_median": round(statistics.median(r["dd"] for r in results), 2),
            "dd_worst": round(min(r["dd"] for r in results), 2),
            "within": {str(h): sum(1 for r in results if r["ok"] and r["days"] <= h) for h in (10, 20, 60)},
            # stabilność: średni wynik w starszej i nowszej połowie prób (obie muszą być dodatnie, żeby mówić o przewadze)
            "half_means": [round(statistics.fmean(rets[:len(rets) // 2]), 2), round(statistics.fmean(rets[len(rets) // 2:]), 2)] if len(rets) >= 4 else None,
            "note": "Mało prób to słaby dowód. Wynik z przeszłości nie przenosi się na przyszłość."}


def profile(row: dict, candles: list[list]) -> dict | None:
    cs = _ok(candles)
    if len(cs) < 30:
        return None
    b, liq = band(cs), liquidity(cs)
    year = cs[-252:]
    days = sessions(cs)
    amps250 = [amplitude(c) for c in cs[-250:]]
    return {"ticker": row["ticker"], "name": row["name"], "country": row.get("country"), "region": row.get("region"),
            "sector": row.get("sector") or row.get("theme"), "type": row.get("type"), "currency": world.currency(row["ticker"]),
            "price": cs[-1][C], "as_of": str(cs[-1][D])[:10], "sessions_available": len(cs),
            "low_52w": min(c[L] for c in year), "high_52w": max(c[H] for c in year),
            "amp_p95_250": round(_pctl(amps250, 95), 2), "heat": [[d["date"], d["amplitude"], d["change"]] for d in days],
            "last": days[-1], "stats": {str(n): stats(cs, n) for n in WINDOWS}, "band": b, "liquidity": liq,
            "regime": regime(cs, b, liq), "backtest": backtest(cs),
            "returns60": [round((cs[i][C] / cs[i - 1][C] - 1) * 100, 3) for i in range(max(1, len(cs) - 60), len(cs))]}


# --- ranking i alerty -----------------------------------------------------------------------------
def _events(ticker: str, state: dict, now: datetime) -> tuple[list[str], list[str]]:
    value, mood = plan.evidence(ticker, state, now)
    today, week = now.date().isoformat(), (now + timedelta(days=14)).date().isoformat()
    coming = [f"{e['date'][:10]}: {e['title']}" for e in state.get("calendar", [])
              if e.get("ticker") == ticker and today <= e["date"][:10] <= week]
    return value + mood, coming[:3]


def _valuation(ticker: str, state: dict) -> dict | None:
    m = (state.get("radar", {}).get("models", {}).get(ticker) or {}).get("model")
    if not m:
        return None
    from .value_alerts import band as value_band
    v, (lo, hi) = valuation.per_share(m), value_band(m)
    return {"value": round(v, 2), "low": round(lo, 2) if lo else None, "high": round(hi, 2) if hi else None,
            "note": "model agenta, założenia przykładowe"} if v else None


def ranking(profiles: list[dict], state: dict, now: datetime, top: int = 12) -> list[dict]:
    """Sytuacje warte analizy - nie lista zakupów. Wynik = nietypowość dzisiejszej zmienności + wydarzenia + położenie
    w zakresie; spółki o niskiej płynności są pomijane, bo teoretycznych cen nie da się tam zrealizować."""
    rows = []
    for p in profiles:
        if p.get("type") or p["liquidity"]["level"] in ("niska", "brak danych"):
            continue
        s20 = p["stats"].get("20")
        if not s20:
            continue
        events, coming = _events(p["ticker"], state, now)
        unusual = p["last"]["amplitude"] / s20["amp_median"] if s20["amp_median"] else 1
        b = p["band"]
        score = min(unusual, 4) + 1.5 * len(events) + (1 if coming else 0) + (1 if b and b["position"] != "w zakresie" else 0) + len(p["regime"]) * 0.5
        s5, bt, val = p["stats"].get("5"), p["backtest"], _valuation(p["ticker"], state)
        pro, con = [], []
        if b and b["returns"] >= 3:
            pro.append(f"W ostatnich {b['sessions']} sesjach kurs {b['returns']} razy przeszedł między {b['low']:.2f} a {b['high']:.2f}.")
        if val and p["currency"] == "USD" and p["price"] < val["value"]:
            pro.append(f"Cena jest poniżej wyceny z modelu agenta ({val['value']:g} USD, założenia przykładowe).")
        if bt and bt.get("trials", 0) >= 5 and bt["ret_median"] > 0:
            pro.append(f"Test historyczny: {bt['successes']} z {bt['trials']} prób zakończonych powrotem, mediana {bt['ret_median']:+.1f}% po kosztach.")
        con += p["regime"]
        if bt and bt.get("trials", 0) < 5:
            con.append("Za mało prób w teście historycznym, żeby cokolwiek z niego wnioskować.")
        if val and p["currency"] == "USD" and p["price"] > val["value"]:
            con.append(f"Cena jest powyżej wyceny z modelu agenta ({val['value']:g} USD, założenia przykładowe).")
        if not events:
            con.append("Brak wydarzeń w bazie agenta - ruch jest niewyjaśniony.")
        rows.append({
            "ticker": p["ticker"], "name": p["name"], "sector": p["sector"], "country": p["country"], "score": round(score, 2),
            "price": p["price"], "currency": p["currency"], "as_of": p["as_of"],
            "range5": [s5["low"], s5["high"]] if s5 else None, "amp_mean20": s20["amp_mean"], "amp_today": p["last"]["amplitude"],
            "band": b and {k: b[k] for k in ("low", "high", "returns", "return_sessions_median", "breakouts", "failed_returns", "position")},
            "turnover_avg20": p["liquidity"]["turnover_avg20"], "liquidity": p["liquidity"]["level"], "valuation": val,
            "events": events[:3], "upcoming": coming,
            "result_after_costs": bt and bt.get("trials") and {k: bt[k] for k in ("trials", "successes", "ret_median", "ret_worst", "cost_pct")},
            "adverse": (f"Najgorsza próba w teście: {bt['ret_worst']:+.1f}%. " if bt and bt.get("trials") else "")
            + (f"Największe obsunięcie w roku: {p['stats']['365']['max_drawdown']:.0f}%." if p["stats"].get("365") else
               "Za krótka historia, żeby policzyć roczne obsunięcie."),
            "pro": pro, "con": con,
            "quality": f"Yahoo Finance, świece dzienne do {p['as_of']}, {p['sessions_available']} sesji; bez spreadu i free floatu."})
    return sorted(rows, key=lambda r: -r["score"])[:top]


def conditions(p: dict, state: dict) -> dict[str, str]:
    """Aktywne warunki alertów zmienności dla spółki: nazwa -> opis z danymi i okresem odniesienia."""
    out = {}
    price, cur = p["price"], p["currency"]
    if price <= p["low_52w"] * 1.02:
        out["blisko minimum z roku"] = f"Kurs {price:g} {cur} jest w odległości 2% od minimum z 252 sesji ({p['low_52w']:g}). Historyczne minimum nie jest dnem - sprawdź, czy nie zmieniły się fundamenty."
    if price >= p["high_52w"] * 0.98:
        out["blisko maksimum z roku"] = f"Kurs {price:g} {cur} jest w odległości 2% od maksimum z 252 sesji ({p['high_52w']:g})."
    b = p["band"]
    if b and b["left"]:
        out["opuszczenie zakresu"] = f"Kurs od co najmniej 10 sesji jest {b['position']} {b['low']:.2f}-{b['high']:.2f} {cur} (zakres z {b['sessions']} sesji)."
    s20 = p["stats"].get("20")
    if s20 and p["last"]["amplitude"] >= max(p["amp_p95_250"], 1.5 * s20["amp_median"]):
        out["nietypowa zmienność"] = (f"Amplituda sesji {p['as_of']}: {p['last']['amplitude']:.1f}% - w górnych 5% z 250 sesji "
                                      f"(mediana z 20 sesji: {s20['amp_median']:.1f}%).")
    r = p["liquidity"]["turnover_ratio"]
    if r and (r >= 2 or r <= 0.5):
        out["zmiana płynności"] = f"Średni obrót z 20 sesji to {r:.1f} średniej z 250 sesji."
    if any("Amplituda z ostatnich 20 sesji" in f for f in p["regime"]):
        out["zmiana zachowania"] = next(f for f in p["regime"] if "Amplituda z ostatnich 20 sesji" in f) + " Wcześniejsze zakresy mogą nie być już reprezentatywne."
    val = _valuation(p["ticker"], state)
    if val and cur == "USD" and abs(price / val["value"] - 1) >= 0.3:
        out["rozbieżność ceny i wartości"] = (f"Cena {price:g} USD jest {abs(price / val['value'] - 1) * 100:.0f}% "
                                              f"{'powyżej' if price > val['value'] else 'poniżej'} wyceny z modelu agenta "
                                              f"({val['value']:g} USD, przedział {val['low']}-{val['high']}; założenia przykładowe).")
    return out


def alerts(profiles: list[dict], state: dict, now: datetime) -> list[dict]:
    """Alerty tylko dla spółek obserwowanych i z planu kupna; każdy warunek zgłaszany raz, dopóki nie ustąpi."""
    mine = {c["ticker"] for c in config.WATCHLIST} | {lv["ticker"] for lv in plan.load()}
    seen = state.setdefault("vol_conditions", {})
    out = []
    for p in profiles:
        t = p["ticker"]
        if t not in mine:
            continue
        cur = conditions(p, state)
        first, old = t not in seen, set(seen.get(t, []))
        seen[t] = sorted(cur)
        if first:                 # pierwsza obserwacja: zapamiętaj stan bez alertu
            continue
        for name, text in cur.items():
            if name in old:
                continue
            gaps = p["liquidity"]["zero_volume_days20"] > 0
            out.append({"subject": f"Zmienność {t}: {name}", "priority": outbox.WARN, "link": outbox.link(ticker=t),
                        "text": "\n".join([f"🌡 {t}: {name}", text,
                                           f"Źródło: Yahoo Finance, świece dzienne (opóźnione). Dane do sesji {p['as_of']}, policzone {now.astimezone(config.PL_TZ):%d.%m %H:%M} czasu PL.",
                                           f"Niepewność: {'wysoka - w danych są dni bez obrotu' if gaps else 'średnia - dane dzienne, bez spreadu i notowań śróddziennych'}.",
                                           "Przyczyna: nieustalona. Zmienność nie oznacza okazji. To informacja, nie rekomendacja."])})
    return out


def update(now: datetime, state: dict, chart_dir: Path, out_path: Path, force: bool = False) -> list[dict]:
    """Przelicza zmienność z plików wykresów, zapisuje volatility.json i zwraca alerty."""
    try:
        if not force and now - datetime.fromisoformat(state.get("volatility_updated", "")) < REFRESH:
            return []
    except ValueError:
        pass
    rows = (state.get("world") or {}).get("rows", [])
    profiles = []
    for r in rows:
        if r.get("type") == "index":
            continue
        try:
            doc = json.loads((Path(chart_dir) / world.chart_name(r["ticker"])).read_text(encoding="utf-8"))
            p = profile(r, doc.get("candles", []))
        except (OSError, json.JSONDecodeError, ZeroDivisionError, statistics.StatisticsError) as exc:
            log.warning("Zmienność %s: %s", r["ticker"], exc)
            continue
        if p:
            profiles.append(p)
    if not profiles:
        return []
    rank = ranking(profiles, state, now)
    state["volatility_updated"] = now.isoformat()
    keep = ("ticker", "name", "sector", "price", "currency", "range5", "amp_mean20", "amp_today", "band", "liquidity",
            "valuation", "events", "upcoming", "result_after_costs", "adverse", "pro", "con")
    state["volatility_rank"] = [{k: r[k] for k in keep} for r in rank[:8]]
    doc = {"updated": now.isoformat(), "source": "Yahoo Finance - świece dzienne (dane opóźnione, skorygowane o splity)",
           "unit": "sesje giełdowe", "windows": list(WINDOWS), "assumed_cost_pct": ASSUMED_COST_PCT,
           "missing": ["spread", "free float", "zawieszenia handlu", "kapitalizacja"], "ranking": rank, "profiles": profiles,
           "disclaimer": "Kolor i ranking opisują skalę zmienności i liczbę wydarzeń, nie atrakcyjność inwestycji."}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, out_path)
    return alerts(profiles, state, now)


# --- zachowanie w ciągu dnia (rynek USA, świece 15-minutowe z handlem przed i po sesji) ----------------
BUCKETS = [("Przed sesją (4:00-9:30)", 240, 570), ("Pierwsze 15 minut", 570, 585), ("Pierwsze 30 minut", 570, 600),
           ("Pierwsze 60 minut", 570, 630), ("Środek sesji (10:30-15:00)", 630, 900), ("Ostatnia godzina", 900, 960),
           ("Po sesji (16:00-20:00)", 960, 1200)]


def intraday(bars: list[list]) -> dict:
    """bars: [[epoch, o, h, l, c, wolumen], ...]. Średnia amplituda i udział w wolumenie dla pór dnia, czas Nowego Jorku."""
    days: dict = {}
    for b in bars:
        ny = datetime.fromtimestamp(b[0], config.NY_TZ)
        days.setdefault(ny.date().isoformat(), []).append((ny.hour * 60 + ny.minute, b))
    out = []
    for name, a, z in BUCKETS:
        amps, shares = [], []
        for rows in days.values():
            part = [b for m, b in rows if a <= m < z]
            total = sum(b[5] for _, b in rows)
            if not part:
                continue
            lo = min(b[3] for b in part)
            amps.append((max(b[2] for b in part) - lo) / lo * 100)
            if total:
                shares.append(sum(b[5] for b in part) / total * 100)
        out.append({"bucket": name, "days": len(amps), "amp_mean": round(statistics.fmean(amps), 2) if amps else None,
                    "volume_share": round(statistics.fmean(shares), 1) if shares else None})
    return {"days": len(days), "buckets": out, "timezone": "America/New_York",
            "note": "Godziny czasu Nowego Jorku; w dni skrócone i święta sesja wygląda inaczej. Wolumen przed i po sesji "
                    "bywa w tym źródle zerowy. Dostępność tych godzin zależy od brokera. Handlu nocnego źródło nie podaje."}
