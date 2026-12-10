"""Alerty zmiany modelowej wartości spółki i nowych wydarzeń w kalendarzu (debiuty, wyniki).

Wartość liczy ten sam model DCF co RADAR. Alert powstaje, gdy zmieniły się DANE wejściowe (przychody, marża,
liczba akcji, gotówka, dług) - nie cena. Założenia wzrostu i docelowej marży są przykładowe i tu się nie zmieniają.
"""
from __future__ import annotations

from datetime import datetime

from . import config, outbox, plan
from .radar import valuation

INPUTS = {"revenue": "przychody (USD)", "marginNow": "obecna marża wolnej gotówki", "shares": "liczba akcji",
          "cash": "gotówka (USD)", "debt": "dług (USD)"}
MIN_CHANGE = 5.0     # % zmiany wyceny, od której wysyłamy alert


def _fmt(k: str, v: float) -> str:
    if k == "marginNow":
        return f"{v * 100:.1f}%"
    return f"{v / 1e9:.2f} mld" if abs(v) >= 1e9 else f"{v:,.0f}".replace(",", " ")


def band(model: dict) -> tuple[float | None, float | None]:
    """Przedział niepewności: wzrost i docelowa marża o 5 pkt proc. niżej i wyżej niż w scenariuszu bazowym."""
    def alt(d: float):
        return valuation.per_share({**model, "g1": model["g1"] + d, "g2": model["g2"] + d / 2, "marginT": model["marginT"] + d})
    return alt(-0.05), alt(0.05)


def check_value(now: datetime, state: dict, quotes: dict) -> list[dict]:
    out = []
    models = state.setdefault("radar", {}).setdefault("models", {})
    for c in state.get("companies", []):
        t = c["ticker"]
        fresh = valuation.baseline_from_fundamentals(c.get("fundamentals") or {})
        stored = models.get(t)
        if not fresh or not stored or not stored.get("model"):
            continue
        old_m = stored["model"]
        new_m = {**old_m, **{k: fresh[k] for k in INPUTS}}
        old_v, new_v = valuation.per_share(old_m), valuation.per_share(new_m)
        if not old_v or not new_v or old_v <= 0:
            continue
        pct = (new_v / old_v - 1) * 100
        changed = [(k, old_m.get(k) or 0, new_m[k]) for k in INPUTS
                   if abs((new_m[k] or 0) - (old_m.get(k) or 0)) > 1e-9 * max(1.0, abs(old_m.get(k) or 0))]
        if abs(pct) < MIN_CHANGE:
            continue
        lo, hi = band(new_m)
        price = (quotes.get(t) or {}).get("price")
        lines = [f"🧮 {t}: modelowa wartość {pct:+.1f}%",
                 f"Poprzednia wycena: {old_v:.2f} USD na akcję (z {str(stored.get('od', ''))[:10] or 'wcześniej'}).",
                 f"Nowa wycena: {new_v:.2f} USD na akcję.",
                 (f"Przedział niepewności: {lo:.2f}-{hi:.2f} USD (wzrost i marża o 5 pkt proc. niżej lub wyżej)."
                  if lo and hi else "Przedział niepewności: brak danych do policzenia."),
                 "", "Co się zmieniło w danych wejściowych (Yahoo Finance - potwierdź w raporcie spółki):"]
        lines += [f"• {INPUTS[k]}: było {_fmt(k, a)}, jest {_fmt(k, b)}" for k, a, b in changed]
        lines += ["", "Założenia modelu (wzrost 20% i 10% rocznie, docelowa marża 25%, stopa 10%) są przykładowe i się nie zmieniły. "
                      "Własne założenia ustawisz w zakładce Wartość."]
        if price:
            lines.append(f"Cena rynkowa: {price:.2f} USD. Zmiana ceny to nie zmiana wartości - ten alert wynika z danych firmy, nie z kursu.")
        lines.append("To informacja, nie rekomendacja.")
        out.append({"subject": f"Wartość {t}: {pct:+.1f}%", "text": "\n".join(lines),
                    "priority": outbox.CRIT if abs(pct) >= 20 else outbox.WARN, "link": outbox.link(ticker=t)})
        models[t] = {**stored, "model": new_m, "od": now.isoformat(), "poprzednia_wycena": old_v}
    return out


def check_events(now: datetime, state: dict) -> list[dict]:
    """Nowe debiuty, zmiany ich terminu lub warunków oraz nowe terminy wyników obserwowanych spółek."""
    mine = {c["ticker"] for c in config.WATCHLIST} | {lv["ticker"] for lv in plan.load()}
    cur = {}
    for e in state.get("calendar", []):
        if e.get("type") == "ipo" or (e.get("type") == "earnings" and e.get("ticker") in mine):
            cur[f"{e['type']}|{e['title']}"] = {
                "date": e["date"][:10], "note": e.get("note", ""), "type": e["type"],
                "title": e["title"], "ticker": e.get("ticker"), "confirmed": e.get("confirmed")}
    seen = state.get("seen_events")
    state["seen_events"] = {k: {"date": v["date"], "note": v["note"]} for k, v in cur.items()}
    if seen is None:          # pierwsze uruchomienie: zapamiętaj stan, bez zalewu alertów
        return []
    out = []
    today = now.astimezone(config.PL_TZ).date().isoformat()
    for k, e in cur.items():
        if e["date"] < today:
            continue
        old = seen.get(k)
        status = "potwierdzony" if e["confirmed"] else "oczekiwany - niepotwierdzony w źródle oficjalnym"
        what = None
        if old is None:
            what = "Nowy debiut w kalendarzu" if e["type"] == "ipo" else "Nowy termin wyników"
        elif old["date"] != e["date"]:
            what = f"Zmiana terminu (było {old['date']})"
        elif e["type"] == "ipo" and old["note"] != e["note"]:
            what = "Zmiana warunków oferty (np. przedział ceny)"
        if not what:
            continue
        text = "\n".join(x for x in [f"🗓 {what}: {e['title']}", f"Termin: {e['date']} ({status}).", e["note"],
                                     "Lock-upów i emisji akcji kalendarz nie obejmuje - o nich informuje skaner wiadomości, "
                                     "gdy pojawi się źródło.", "To informacja, nie rekomendacja."] if x)
        out.append({"subject": f"{what}: {e['title']}"[:90], "text": text, "priority": outbox.INFO,
                    "link": outbox.link(ticker=e["ticker"]) if e["ticker"] else outbox.link("kalendarz")})
    return out[:6]
