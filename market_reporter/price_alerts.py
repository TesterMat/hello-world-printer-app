"""Alerty zmian ceny: domyślne progi od poprzedniego zamknięcia i własne reguły użytkownika.

Reguły (Telegram):  /alert NVDA 5 1h        zmiana o 5% w ciągu godziny (1m, 5m, 15m, 1h, 1d, 3d, 7d, 30d)
                    /alert NVDA 10 zakup 120   10% od Twojej ceny zakupu (albo: od 120 - własna cena odniesienia)
                    /alert NVDA 15 szczyt   15% poniżej szczytu z 12 miesięcy
                    /alert NVDA cena 150    dojście do konkretnej ceny
                    /alerty, /usunalert 3   dopisek wzrost albo spadek ogranicza kierunek
Alert ceny to etap pierwszy: fakt, skala, czas i źródło. Przyczyny nie zgadujemy - analiza przychodzi osobno.
"""
from __future__ import annotations

import json
import os
import threading
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

from . import config, outbox, plan, world

_lock = threading.Lock()
WINDOWS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600}      # sekundy - z odczytów zebranych przez agenta
DAYS = {"1d": 1, "3d": 3, "7d": 7, "30d": 30}                 # dni - z dziennych cen zamknięcia
PERIOD_PL = {"1m": "1 minuty", "5m": "5 minut", "15m": "15 minut", "1h": "1 godziny", "1d": "1 dnia", "3d": "3 dni",
             "7d": "7 dni", "30d": "30 dni", "zamkniecie": "poprzedniego zamknięcia", "zakup": "Twojej ceny zakupu",
             "od": "Twojej ceny odniesienia", "szczyt": "szczytu z 12 miesięcy"}
MAX_AGE_MIN = 30          # starszego odczytu nie używamy do alertów minutowych i godzinowych
SPLIT_SUSPECT = 40.0      # tak duża zmiana może być splitem albo błędem danych
ANALYSIS_FROM = 3.0       # od jakiej zmiany zamawiamy pogłębioną analizę (etap drugi)
_samples: dict[str, deque] = {}
_chart_cache: dict = {}


def path() -> Path:
    return Path(os.environ.get("RI_PRICE_ALERTS_FILE", "state/price_alerts.json"))


def steps() -> list[float]:
    try:
        vals = sorted({float(x) for x in os.environ.get("PRICE_ALERT_STEPS", "1,3,5,10,15,20").split(",") if x.strip()})
        return [v for v in vals if v > 0]
    except ValueError:
        return [1, 3, 5, 10, 15, 20]


def load() -> dict:
    try:
        doc = json.loads(path().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        doc = {}
    return {"rules": doc.get("rules", []), "ladder": doc.get("ladder", {}), "pending": doc.get("pending", []),
            "next_id": doc.get("next_id", 1)}


def save(doc: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


# --- dane odniesienia -----------------------------------------------------------------------------
def record(ticker: str, price: float, ts: float) -> None:
    """Zapamiętuje odczyt (najwyżej jeden na 5 s, przez nieco ponad godzinę)."""
    dq = _samples.setdefault(ticker, deque())
    if not dq or ts - dq[-1][0] >= 5:
        dq.append((ts, price))
    while dq and ts - dq[0][0] > 3700:
        dq.popleft()


def window_ref(ticker: str, seconds: int, ts: float) -> float | None:
    """Cena sprzed danego czasu. Bez odczytu z tamtej chwili nie ma alertu - niczego nie interpolujemy."""
    tol = max(10, seconds * 0.2)
    best = None
    for t, p in _samples.get(ticker, ()):
        if seconds <= ts - t <= seconds + tol:
            best = p   # najmłodszy odczyt mieszczący się w oknie
    return best


def daily_closes(ticker: str, chart_dir: Path | None) -> list[list]:
    if not chart_dir:
        return []
    f = Path(chart_dir) / world.chart_name(ticker)
    try:
        m = f.stat().st_mtime
    except OSError:
        return []
    hit = _chart_cache.get(ticker)
    if not hit or hit[0] != m:
        try:
            candles = json.loads(f.read_text(encoding="utf-8")).get("candles", [])
        except (OSError, json.JSONDecodeError):
            candles = []
        hit = _chart_cache[ticker] = (m, [[c[0], c[4]] for c in candles[-60:]])
    return hit[1]


def days_ref(ticker: str, days: int, now: datetime, chart_dir: Path | None) -> float | None:
    """Zamknięcie sprzed N dni kalendarzowych (ostatnia sesja nie późniejsza niż ta data). Ceny Yahoo są skorygowane o splity."""
    cut = (now.astimezone(config.NY_TZ).date() - timedelta(days=days)).isoformat()
    older = [c for d, c in daily_closes(ticker, chart_dir) if str(d)[:10] <= cut]
    return older[-1] if older else None


def fresh(q: dict, now: datetime) -> bool:
    as_of = str(q.get("as_of") or "")
    if len(as_of) == 10:      # Yahoo podaje tylko dzień ostatniej sesji
        return as_of == now.astimezone(config.NY_TZ).date().isoformat()
    try:
        return (now - datetime.fromisoformat(as_of)).total_seconds() <= MAX_AGE_MIN * 60
    except (TypeError, ValueError):
        return False


def session_label(ticker: str, now: datetime, session: dict | None) -> str:
    if "." in ticker or ticker.startswith("^") or "=" in ticker:
        return ""
    if not session or not session.get("is_session"):
        return "Rynek w USA jest dziś zamknięty albo nie znam godzin sesji."
    o, c = datetime.fromisoformat(session["open"]), datetime.fromisoformat(session["close"])
    if o <= now <= c:
        return "Sesja regularna w USA."
    return ("Przed otwarciem sesji w USA (handel przedsesyjny - mały obrót, ceny mniej wiarygodne)." if now < o else
            "Po zamknięciu sesji w USA (handel posesyjny - mały obrót, ceny mniej wiarygodne).")


# --- treść ----------------------------------------------------------------------------------------
def _priority(pct: float) -> str:
    a = abs(pct)
    if a >= SPLIT_SUSPECT:
        return outbox.WARN
    return outbox.CRIT if a >= 10 else outbox.WARN if a >= 3 else outbox.INFO


def render(ticker: str, q: dict, pct: float, period: str, ref: float, thr: float, now: datetime, state: dict,
           session: dict | None, analysis: bool) -> str:
    cur = q.get("currency") or world.currency(ticker)
    pl = now.astimezone(config.PL_TZ)
    src = q.get("source") or "Yahoo Finance (opóźnienie ok. 15 min)"
    lines = [f"{'📈' if pct > 0 else '📉'} {ticker}: {pct:+.1f}% od {PERIOD_PL.get(period, period)} (próg {thr:g}%)",
             f"Teraz {q['price']:.2f} {cur}, punkt odniesienia {ref:.2f} {cur}. Odczyt {pl:%d.%m %H:%M} czasu PL.",
             f"Źródło ceny: {src}." + ("" if fresh(q, now) else " Uwaga: odczyt może być nieaktualny.")]
    label = session_label(ticker, now, session)
    if label:
        lines.append(label)
    if abs(pct) >= SPLIT_SUSPECT:
        lines.append("⚠️ Tak duża zmiana może wynikać ze splitu akcji, innego zdarzenia korporacyjnego albo błędu danych. "
                     "Sprawdź u brokera, zanim uznasz ją za prawdziwą.")
    value, mood = plan.evidence(ticker, state, now)
    lines += ["", "Przyczyna: nieustalona."]
    if value or mood:
        lines.append("Informacje z ostatnich 48 h o tej spółce (zbieżność w czasie to nie dowód przyczyny):")
        lines += [f"• {x}" for x in (value + mood)[:4]]
    else:
        lines.append("W bazie agenta nie ma nowych informacji o tej spółce z ostatnich 48 h.")
    lines += ["", "Etap 1 z 2: szybkie powiadomienie. " + (
        "Pogłębiona analiza (dokumenty, konkurencja, pięć filarów, wpływ na wartość) przyjdzie osobno po weryfikacji."
        if analysis else "Pogłębionej analizy nie będzie (mała zmiana albo brak klucza AI) - możesz o nią poprosić: /pelny " + ticker),
        "Zmiana ceny to nie zmiana wartości firmy. To informacja, nie rekomendacja."]
    return "\n".join(lines)


# --- sprawdzanie ----------------------------------------------------------------------------------
def _ladder(doc: dict, ticker: str, q: dict, now: datetime) -> tuple[float, float] | None:
    """Domyślne progi od poprzedniego zamknięcia. Każdy próg raz na sesję w danym kierunku; zgłaszamy najwyższy nowy."""
    prev = q.get("prev_close")
    if not prev:
        return None
    pct = (q["price"] / prev - 1) * 100
    st = doc["ladder"].get(ticker)
    if not st or abs(st["prev"] / prev - 1) > 1e-6:      # nowe zamknięcie = nowa sesja = progi od nowa
        st = doc["ladder"][ticker] = {"prev": prev, "fired": []}
    sign = 1 if pct > 0 else -1
    new = [s for s in steps() if abs(pct) >= s and s * sign not in st["fired"]]
    if not new:
        return None
    st["fired"] += [s * sign for s in new]
    return pct, max(new)


def _rule_change(r: dict, q: dict, now: datetime, state: dict, chart_dir: Path | None) -> tuple[float, float] | None:
    """(zmiana %, cena odniesienia) dla reguły albo None, gdy brak wiarygodnych danych."""
    t, per, price = r["ticker"], r["okres"], q["price"]
    if per in WINDOWS:
        ref = window_ref(t, WINDOWS[per], now.timestamp()) if fresh(q, now) else None
    elif per in DAYS:
        ref = days_ref(t, DAYS[per], now, chart_dir)
    elif per == "zamkniecie":
        ref = q.get("prev_close")
    elif per == "szczyt":
        ref = max(plan._peak(t, state, price), q.get("peak") or 0)
    else:
        ref = r.get("ref")
    return ((price / ref - 1) * 100, ref) if ref else None


def check(now: datetime, quotes: dict, state: dict, chart_dir: Path | None = None, session: dict | None = None,
          ai: bool = False) -> list[dict]:
    """Zwraca powiadomienia {'subject', 'text', 'priority', 'link'}. Bezpieczne dla kilku wątków."""
    out = []
    ts = now.timestamp()
    with _lock:
        doc = load()
        before = json.dumps(doc, sort_keys=True)
        watched = {c["ticker"] for c in config.WATCHLIST} | {lv["ticker"] for lv in plan.load()} | {r["ticker"] for r in doc["rules"]}
        for t in watched:
            q = quotes.get(t)
            if not q or not q.get("price"):
                continue
            record(t, q["price"], ts)
            hit = _ladder(doc, t, q, now)
            if hit:
                pct, thr = hit
                analysis = ai and abs(pct) >= ANALYSIS_FROM and abs(pct) < SPLIT_SUSPECT
                out.append({"subject": f"Cena {t}: {pct:+.1f}% od zamknięcia", "priority": _priority(pct),
                            "text": render(t, q, pct, "zamkniecie", q["prev_close"], thr, now, state, session, analysis),
                            "link": outbox.link(ticker=t)})
                if analysis:
                    doc["pending"].append({"ticker": t, "time": now.isoformat(), "pct": round(pct, 2), "okres": "zamkniecie"})
        for r in doc["rules"]:
            q = quotes.get(r["ticker"])
            if not q or not q.get("price"):
                continue
            if r["okres"] == "cena":
                reached = q["price"] <= r["ref"] if r["kierunek"] == "spadek" else q["price"] >= r["ref"]
                away = q["price"] >= r["ref"] * 1.02 if r["kierunek"] == "spadek" else q["price"] <= r["ref"] * 0.98
                if r.get("armed", True) and reached:
                    r["armed"] = False
                    cur = q.get("currency") or world.currency(r["ticker"])
                    out.append({"subject": f"Cena {r['ticker']}: poziom {r['ref']:g}", "priority": outbox.WARN,
                                "link": outbox.link(ticker=r["ticker"]),
                                "text": f"🎯 {r['ticker']} doszedł do Twojego poziomu {r['ref']:g} {cur} (teraz {q['price']:.2f} {cur}).\n"
                                        f"Źródło ceny: {q.get('source') or 'Yahoo Finance (opóźnienie ok. 15 min)'}.\n"
                                        "Przyczyna: nieustalona. To przypomnienie, nie rekomendacja."})
                elif not r.get("armed", True) and away:
                    r["armed"] = True
                continue
            ch = _rule_change(r, q, now, state, chart_dir)
            if not ch:
                continue
            pct, ref = ch
            ok_dir = r["kierunek"] == "oba" or (r["kierunek"] == "wzrost") == (pct > 0)
            if r.get("armed", True) and ok_dir and abs(pct) >= r["prog"]:
                r["armed"] = False
                analysis = ai and abs(pct) >= ANALYSIS_FROM and abs(pct) < SPLIT_SUSPECT
                out.append({"subject": f"Cena {r['ticker']}: {pct:+.1f}% ({r['okres']})", "priority": _priority(pct),
                            "text": render(r["ticker"], q, pct, r["okres"], ref, r["prog"], now, state, session, analysis),
                            "link": outbox.link(ticker=r["ticker"])})
                if analysis:
                    doc["pending"].append({"ticker": r["ticker"], "time": now.isoformat(), "pct": round(pct, 2), "okres": r["okres"]})
            elif not r.get("armed", True) and abs(pct) < r["prog"] / 2:
                r["armed"] = True      # ponowne uzbrojenie dopiero, gdy zmiana spadnie poniżej połowy progu
        doc["pending"] = doc["pending"][-10:]
        if json.dumps(doc, sort_keys=True) != before:
            save(doc)
    return out


def take_pending(max_n: int = 2) -> list[dict]:
    """Zdarzenia czekające na pogłębioną analizę (etap drugi)."""
    with _lock:
        doc = load()
        taken, doc["pending"] = doc["pending"][:max_n], doc["pending"][max_n:]
        if taken:
            save(doc)
    return taken


# --- komendy --------------------------------------------------------------------------------------
HELP = ("Przykłady:\n/alert NVDA 5 1h - zmiana o 5% w godzinę (okresy: 1m, 5m, 15m, 1h, 1d, 3d, 7d, 30d, zamkniecie)\n"
        "/alert NVDA 10 zakup 120 - 10% od ceny zakupu 120\n/alert NVDA 8 od 135 - 8% od własnej ceny odniesienia\n"
        "/alert NVDA 15 szczyt - 15% poniżej szczytu z 12 mies.\n/alert NVDA cena 150 - dojście do ceny 150\n"
        "Dopisek wzrost albo spadek ogranicza kierunek. Lista: /alerty. Usuwanie: /usunalert NUMER")


def describe(r: dict) -> str:
    if r["okres"] == "cena":
        return f"#{r['id']} {r['ticker']}: cena {'≤' if r['kierunek'] == 'spadek' else '≥'} {r['ref']:g}"
    ref = f" ({r['ref']:g})" if r.get("ref") else ""
    kier = "" if r["kierunek"] == "oba" else f", tylko {r['kierunek']}"
    return f"#{r['id']} {r['ticker']}: {r['prog']:g}% od {PERIOD_PL.get(r['okres'], r['okres'])}{ref}{kier}" + ("" if r.get("armed", True) else " - już zgłoszony")


def command(text: str, quotes: dict, now: datetime) -> str | None:
    parts = text.strip().split()
    if not parts or parts[0].lower() not in ("/alert", "/alerty", "/usunalert", "/usuńalert"):
        return None
    cmd = parts[0].lower()
    with _lock:
        doc = load()
        if cmd == "/alerty":
            mine = "\n".join(describe(r) for r in doc["rules"]) or "Nie masz własnych reguł."
            return (f"Twoje reguły:\n{mine}\n\nDomyślnie zgłaszam też zmiany obserwowanych spółek o "
                    f"{', '.join(f'{s:g}%' for s in steps())} od poprzedniego zamknięcia.\n\n{HELP}")
        if cmd != "/alert":
            if len(parts) < 2 or not parts[1].lstrip("#").isdigit():
                return "Podaj numer reguły, np. /usunalert 3 (numery pokazuje /alerty)."
            n, before = int(parts[1].lstrip("#")), len(doc["rules"])
            doc["rules"] = [r for r in doc["rules"] if r["id"] != n]
            save(doc)
            return f"Usunięto regułę #{n}." if len(doc["rules"]) < before else f"Nie ma reguły #{n}."
        if len(parts) < 3:
            return HELP
        ticker = parts[1].upper()
        if ticker not in plan.known_tickers():
            return f"Nie śledzę notowań {ticker}. Symbole są w zakładce Świat."
        rest = [p.lower() for p in parts[2:]]
        kier = next((k for k in ("wzrost", "spadek") if k in rest), "oba")
        rest = [p for p in rest if p not in ("wzrost", "spadek")]
        price_now = (quotes.get(ticker) or {}).get("price")
        rule = {"id": doc["next_id"], "ticker": ticker, "kierunek": kier, "armed": True, "dodano": now.isoformat()}
        if rest and rest[0] == "cena":
            level = plan._num(rest[1]) if len(rest) > 1 else None
            if level is None:
                return HELP
            if kier == "oba":
                if not price_now:
                    return "Nie mam teraz kursu tej spółki - dopisz wzrost albo spadek, żebym wiedział, z której strony czekać."
                rule["kierunek"] = "spadek" if price_now > level else "wzrost"
            rule.update(okres="cena", ref=level, prog=0)
        else:
            prog = plan._num(rest[0].rstrip("%")) if rest else None
            per = (rest[1] if len(rest) > 1 else "").replace("zamknięcie", "zamkniecie")
            if prog is None or per not in PERIOD_PL:
                return HELP
            rule.update(okres=per, prog=prog)
            if per in ("zakup", "od"):
                ref = plan._num(rest[2]) if len(rest) > 2 else None
                if ref is None:
                    return f"Podaj cenę odniesienia, np. /alert {ticker} {prog:g} {per} 120"
                rule["ref"] = ref
            if per == "szczyt" and kier == "oba":
                rule["kierunek"] = "spadek"
        doc["rules"].append(rule)
        doc["next_id"] += 1
        save(doc)
    note = ""
    if rule["okres"] in WINDOWS:
        note = ("\nOkresy minutowe i godzinowe działają tylko w trybie lokalnym z cenami na żywo; "
                "bez nich agent ma odczyt co kilka-kilkanaście minut i takiej zmiany może nie zobaczyć.")
    return f"Zapisane: {describe(rule)}.{note}\nDam znać raz, a potem ponownie dopiero, gdy zmiana najpierw wyraźnie się cofnie."
