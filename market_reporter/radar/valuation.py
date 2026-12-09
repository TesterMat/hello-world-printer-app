"""Model DCF (ten sam co w aplikacji web/lib/valuation.ts) i propozycje aktualizacji z RADARU."""
from __future__ import annotations

PARAMS = {"g1": "wzrost przychodów lata 1-5", "g2": "wzrost przychodów lata 6-10", "marginT": "docelowa marża FCF",
          "r": "stopa dyskontowa", "revenue": "przychody bazowe (USD)", "shares": "liczba akcji",
          "cash": "gotówka (USD)", "debt": "dług (USD)"}
BASE_SCENARIO = {"g1": 0.20, "g2": 0.10, "marginT": 0.25}


def per_share(m: dict) -> float | None:
    rev, shares, r, tg = m.get("revenue"), m.get("shares"), m.get("r", 0.10), m.get("tg", 0.03)
    if not rev or not shares or r <= tg:
        return None
    pv, fcf = 0.0, 0.0
    for t in range(1, 11):
        rev *= 1 + (m["g1"] if t <= 5 else m["g2"])
        margin = m.get("marginNow", 0) + (m["marginT"] - m.get("marginNow", 0)) * t / 10
        fcf = rev * margin
        pv += fcf / (1 + r) ** t
    tv = fcf * (1 + tg) / (r - tg) / (1 + r) ** 10
    return (pv + tv + (m.get("cash") or 0) - (m.get("debt") or 0)) / shares


def baseline_from_fundamentals(f: dict) -> dict | None:
    if not f or not f.get("revenue") or not f.get("shares"):
        return None
    return {"revenue": f["revenue"], "marginNow": (f.get("fcf") or 0) / f["revenue"], "shares": f["shares"],
            "cash": f.get("cash") or 0, "debt": f.get("debt") or 0, "r": 0.10, "tg": 0.03, **BASE_SCENARIO}


def propose(model: dict, changes: list[dict], price: float | None, reason: str, uncertainty: str) -> dict | None:
    new = dict(model)
    applied = []
    for ch in changes:
        p = ch.get("parametr")
        try:
            v = float(ch.get("nowa_wartosc"))
        except (TypeError, ValueError):
            continue
        if p in PARAMS:
            applied.append({"parametr": p, "opis": PARAMS[p], "bylo": model.get(p), "jest": v, "uzasadnienie": ch.get("uzasadnienie", "")})
            new[p] = v
    if not applied:
        return None
    old_v, new_v = per_share(model), per_share(new)
    return {"poprzednia_wycena": old_v, "nowa_wycena": new_v, "zmiany": applied, "przyczyna": reason,
            "niepewnosc": uncertainty, "cena_rynkowa": price,
            "margines_bezpieczenstwa": (1 - price / new_v) if new_v and new_v > 0 and price else None,
            "model_po_zmianie": new, "status": "propozycja - nie zastosowano automatycznie"}
