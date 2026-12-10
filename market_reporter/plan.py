"""Plan kupna użytkownika i alerty spadków.

Poziomy ustala użytkownik (Telegram: /kup ANT 110 10000). Agent tylko przypomina, gdy kurs do nich dojdzie,
i dokłada kontekst: dlaczego spadło - wartość czy nastroje. To nie jest rekomendacja.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timedelta
from pathlib import Path

from . import config, world

_lock = threading.Lock()
REARM = 1.03          # poziom uzbraja się ponownie, gdy kurs wróci 3% powyżej niego
DROP_STEPS = (10, 20, 30, 40, 50)
EVIDENCE_HOURS = 48


def plan_path() -> Path:
    return Path(os.environ.get("RI_PLAN_FILE", "state/plan.json"))


def load() -> list[dict]:
    try:
        return json.loads(plan_path().read_text(encoding="utf-8")).get("levels", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save(levels: list[dict]) -> None:
    p = plan_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"levels": levels}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)


def known_tickers() -> set[str]:
    return {t for group in config.TICKERS.values() for t in group} | world.tickers()


def _num(s: str) -> float | None:
    try:
        v = float(s.replace(",", ".").replace("$", "").replace("zł", ""))
        return v if v > 0 else None
    except ValueError:
        return None


def command(text: str, quotes: dict, now: datetime) -> str | None:
    """Obsługa /kup, /plan, /usun. Zwraca odpowiedź albo None, gdy to nie komenda planu."""
    parts = text.strip().split()
    if not parts:
        return None
    cmd = parts[0].lower()
    if cmd not in ("/kup", "/plan", "/usun", "/usuń"):
        return None
    with _lock:
        levels = load()
        if cmd == "/plan":
            if not levels:
                return "Plan jest pusty. Dodaj poziom: /kup ANT 110 10000 (ticker, cena w USD, opcjonalnie kwota w zł)."
            rows = []
            for lv in sorted(levels, key=lambda x: (x["ticker"], -x["cena"])):
                q = quotes.get(lv["ticker"], {}).get("price")
                dist = f", kurs {q:.2f} ({(q / lv['cena'] - 1) * 100:+.1f}% od poziomu)" if q else ""
                amt = f", {lv['kwota_pln']:.0f} zł" if lv.get("kwota_pln") else ""
                rows.append(f"• {lv['ticker']} ≤ {lv['cena']:.2f} {world.currency(lv['ticker'])}{amt}{dist}{'' if lv.get('armed', True) else ' - już zgłoszony'}")
            return "Twój plan kupna:\n" + "\n".join(rows) + "\n\nUsuwanie: /usun ANT 110"
        if len(parts) < 3:
            return "Podaj ticker i cenę, np. /kup ANT 110 10000 albo /usun ANT 110."
        ticker, price = parts[1].upper(), _num(parts[2])
        if price is None:
            return "Nie rozumiem ceny. Przykład: /kup ANT 110 10000"
        if cmd == "/kup":
            if ticker not in known_tickers():
                return f"Nie śledzę notowań {ticker}. Lista spółek jest w zakładce Świat (symbole jak tam, np. NVDA, SAP.DE, 2330.TW)."
            cur = world.currency(ticker)
            amount = _num(parts[3]) if len(parts) > 3 else None
            levels = [lv for lv in levels if not (lv["ticker"] == ticker and abs(lv["cena"] - price) < 1e-9)]
            levels.append({"ticker": ticker, "cena": price, "kwota_pln": amount, "dodano": now.isoformat(), "armed": True})
            save(levels)
            q = quotes.get(ticker, {}).get("price")
            where = ""
            if q:
                where = (f" Teraz kurs to {q:.2f} {cur}, czyli do poziomu brakuje {(1 - price / q) * 100:.1f}% spadku."
                         if q > price else f" Uwaga: kurs ({q:.2f} {cur}) już jest na tym poziomie lub niżej - dam znać przy najbliższym skanie.")
            return (f"Zapisane: dam znać, gdy {ticker} spadnie do {price:.2f} {cur} lub niżej.{where}\n"
                    "Przy alercie napiszę też, dlaczego spadło. Niższa cena sama w sobie nie znaczy, że kurs odbije.")
        before = len(levels)
        levels = [lv for lv in levels if not (lv["ticker"] == ticker and abs(lv["cena"] - price) < 1e-9)]
        save(levels)
        return f"Usunięto poziom {ticker} {price:.2f}." if len(levels) < before else f"Nie mam poziomu {ticker} {price:.2f}. Sprawdź: /plan"


def evidence(ticker: str, state: dict, now: datetime) -> tuple[list[str], list[str]]:
    """(informacje mogące zmieniać wartość, informacje o nastrojach) z ostatnich 48 h."""
    since = (now - timedelta(hours=EVIDENCE_HOURS)).isoformat()
    value, mood = [], []
    for a in state.get("alerts", []):
        sg = a.get("signal") or {}
        if a.get("time", "") < since or not any(x.get("ticker") == ticker for x in sg.get("spolki", [])):
            continue
        (value if sg.get("wartosc_czy_nastroje") in ("wartość firmy", "oba") else mood).append(sg.get("co_sie_wydarzylo", "")[:220])
    for s in state.get("radar", {}).get("statements", []):
        an = s.get("analiza", {})
        if s.get("published", "") < since or ticker not in an.get("spolki", []) or not an.get("istotna"):
            continue
        line = f"{an.get('kto', '')}: {an.get('nowa_informacja', '')}"[:220]
        (value if an.get("wartosc_czy_nastroje") in ("wartość firmy", "oba") else mood).append(line)
    return value[:3], mood[:3]


def _why(ticker: str, state: dict, now: datetime) -> list[str]:
    value, mood = evidence(ticker, state, now)
    lines = ["", "Dlaczego spadło? (ostatnie 48 h)"]
    if value:
        lines += ["⚠️ Są informacje, które mogły zmienić WARTOŚĆ firmy - Twój poziom mógł się zdezaktualizować:"]
        lines += [f"• {v}" for v in value]
    if mood:
        lines += ["Głównie nastroje:"] + [f"• {m}" for m in mood]
    if not value and not mood:
        lines.append("Nie znalazłem nowych informacji o fundamentach. Spadek wygląda na nastroje albo podaż akcji - "
                     "ale mogłem czegoś nie zauważyć.")
    return lines


def _peak(ticker: str, state: dict, price: float) -> float:
    hist = next((c.get("history") or [] for c in state.get("companies", []) if c["ticker"] == ticker), [])
    return max([h["c"] for h in hist] + [price])


def buy_alert(lv: dict, quotes: dict, state: dict, now: datetime) -> str:
    t, q = lv["ticker"], quotes[lv["ticker"]]
    price, cur = q["price"], q.get("currency", "USD")
    lines = [f"🛒 TWÓJ POZIOM KUPNA: {t}",
             f"Kurs {price:.2f} {cur}, Twój poziom {lv['cena']:.2f} {cur}.",
             (f"Cena na żywo: {q['source']}. Przed zleceniem i tak porównaj z ceną u brokera."
              if "Yahoo" not in q.get("source", "Yahoo") else
              "Notowania są opóźnione ok. 15 min - sprawdź aktualną cenę u brokera.")]
    ctx = []
    if q.get("change_pct") is not None:
        ctx.append(f"dziś {q['change_pct']:+.1f}%")
    peak = max(_peak(t, state, price), q.get("peak") or 0)
    if peak > price:
        ctx.append(f"{(price / peak - 1) * 100:.0f}% od szczytu z 12 mies. ({peak:.2f} {cur})")
    if ctx:
        lines.append("Zmiana: " + ", ".join(ctx) + ".")
    fx = quotes.get("USDPLN=X", {}).get("price")
    if lv.get("kwota_pln") and fx and cur == "USD":
        lines.append(f"Plan: {lv['kwota_pln']:.0f} zł ≈ {lv['kwota_pln'] / fx / price:.2f} akcji przy USD/PLN {fx:.4f} (przed kosztami).")
    lines += _why(t, state, now)
    model = state.get("radar", {}).get("models", {}).get(t, {}).get("wycena_na_akcje")
    if model:
        lines += ["", f"Wycena z modelu agenta (założenia przykładowe): {model:.2f} USD - cena jest {abs(price / model - 1) * 100:.0f}% "
                      f"{'powyżej' if price > model else 'poniżej'}."]
    lines += ["", "To przypomnienie o Twoim planie, nie rekomendacja. Dojście do poziomu nie oznacza, że kurs odbije.",
              f"Pełna analiza: napisz /pelny {t}. Poziom zgłoszę ponownie, gdy kurs najpierw wróci powyżej {lv['cena'] * REARM:.2f} {cur}."]
    return "\n".join(lines)


def check_levels(now: datetime, quotes: dict, state: dict) -> list[tuple[str, str]]:
    """Alerty poziomów kupna. Bezpieczne do wołania z kilku wątków (cykl i ceny na żywo)."""
    out: list[tuple[str, str]] = []
    with _lock:
        levels, changed = load(), False
        for lv in levels:
            q = quotes.get(lv["ticker"])
            if not q or not q.get("price"):
                continue
            if lv.get("armed", True) and q["price"] <= lv["cena"]:
                out.append((f"Poziom kupna: {lv['ticker']} {lv['cena']:.2f}", buy_alert(lv, quotes, state, now)))
                lv["armed"], lv["zgloszono"], changed = False, now.isoformat(), True
            elif not lv.get("armed", True) and q["price"] >= lv["cena"] * REARM:
                lv["armed"], changed = True, True
        if changed:
            save(levels)
    return out


def check(now: datetime, quotes: dict, state: dict) -> list[tuple[str, str]]:
    """Zwraca listę (temat, treść) alertów: poziomy kupna i progi spadku od szczytu."""
    out = check_levels(now, quotes, state)
    drops = state.setdefault("drops", {})
    for c in config.WATCHLIST:
        t = c["ticker"]
        q = quotes.get(t)
        if not q or not q.get("price"):
            continue
        price, peak = q["price"], _peak(t, state, q["price"])
        d = drops.get(t)
        fall = (1 - price / peak) * 100
        reached = [s for s in DROP_STEPS if fall >= s]
        if d is None or peak > d["peak"] * 1.001:   # pierwsza obserwacja albo nowy szczyt: zapisz stan bez alertu
            drops[t] = {"peak": peak, "fired": reached if d is None else []}
            if d is None:
                continue
            d = drops[t]
        new = [s for s in reached if s not in d["fired"]]
        if new:
            d["fired"] = sorted(set(d["fired"]) | set(new))
            text = "\n".join([f"📉 {t}: spadek o {fall:.0f}% od szczytu z 12 mies.",
                              f"Szczyt {peak:.2f} USD, teraz {price:.2f} USD (notowania opóźnione)."]
                             + _why(t, state, now)
                             + ["", f"Chcesz dostać sygnał przy konkretnej cenie? Napisz np. /kup {t} {price * 0.95:.0f}"])
            out.append((f"{t}: -{max(new)}% od szczytu", text))
    return out
