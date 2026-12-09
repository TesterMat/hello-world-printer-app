"""Cykl RADARU (co 15 min, wywoływany z cycle.py)."""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path

from .. import config, llm
from . import analyze, collect, credibility, events, reaction, relations, sec_ext, valuation

log = logging.getLogger(__name__)
HERE = Path(__file__).parent
PEOPLE = json.loads((HERE / "people.json").read_text(encoding="utf-8"))
REFRESH = {"insiders": timedelta(hours=6), "facts": timedelta(hours=24), "relations": timedelta(days=30),
           "credibility": timedelta(hours=24)}
MAX_STATEMENTS, MAX_CLAIMS = 200, 600


def _stale(rs: dict, name: str, now: datetime, key: str = "") -> bool:
    ts = rs.setdefault("refreshed", {}).get(name + key)
    return not ts or now - datetime.fromisoformat(ts) > REFRESH[name]


def _mark(rs: dict, name: str, now: datetime, key: str = "") -> None:
    rs.setdefault("refreshed", {})[name + key] = now.isoformat()


def refresh_company_data(rs: dict, companies: list, now: datetime, status: dict) -> None:
    for c in companies:
        t, ident = c["ticker"], c.get("identity", {})
        cik = ident.get("cik")
        if not cik:
            status[f"SEC {t}"] = "Brak CIK - tożsamość niezweryfikowana, pomijam dane SEC"
            continue
        if _stale(rs, "insiders", now, t):
            try:
                trades = sec_ext.form4_trades(cik, ident.get("filings", []))
                rs.setdefault("trades", {})[t] = trades
                rs.setdefault("insiders", {})[t] = sec_ext.insiders_from_trades(trades, t)
                rs.setdefault("press", {})[t] = sec_ext.press_releases(cik, ident.get("filings", []))
                status[f"SEC Form 4 / 8-K {t}"] = f"OK ({len(trades)} formularzy 4)"
            except Exception as exc:
                status[f"SEC Form 4 / 8-K {t}"] = f"Błąd: {str(exc)[:80]}"
            _mark(rs, "insiders", now, t)
        if _stale(rs, "facts", now, t):
            try:
                rs.setdefault("facts", {})[t] = sec_ext.financial_facts(cik)
                status[f"SEC XBRL {t}"] = "OK"
            except Exception as exc:
                status[f"SEC XBRL {t}"] = f"Błąd: {str(exc)[:80]}"
            _mark(rs, "facts", now, t)
        if llm.available() and _stale(rs, "relations", now, t):
            rs.setdefault("relations", {})[t] = relations.build(c)
            _mark(rs, "relations", now, t)
        base = valuation.baseline_from_fundamentals(c.get("fundamentals", {}))
        if base and t not in rs.setdefault("models", {}):
            rs["models"][t] = {"model": base, "od": now.isoformat(), "zrodlo": "dane Yahoo + scenariusz bazowy (założenia)"}


def all_people(rs: dict) -> list[dict]:
    people = list(PEOPLE["people"])
    for ins in rs.get("insiders", {}).values():
        top = [p for p in ins if p["type"] == "zarząd"][:6] + [p for p in ins if p["type"] != "zarząd"][:4]
        known = {p["name"].lower() for p in people}
        people += [p for p in top if p["name"].lower() not in known]
    return people


def context_for(it: collect.Item, rs: dict, people: list, quotes: dict) -> dict:
    prof = [p for p in people if p["name"] in it.people]
    tickers = it.companies or []
    prior = [c for c in rs.get("claims", []) if c["osoba"] in it.people or c["ticker"] in tickers][-12:]
    trades = []
    for t in tickers:
        for f in rs.get("trades", {}).get(t, [])[:8]:
            for x in f["transactions"]:
                trades.append({"spolka": t, "kto": [o["name"] for o in f["owners"]], "data": x["date"], "opis": x["opis"],
                               "akcje": x["shares"], "cena": x["price"], "plan_10b5_1": f["plan_10b5_1"]})
    models = {t: {"model": rs.get("models", {}).get(t, {}).get("model"),
                  "wycena_na_akcje": valuation.per_share(rs["models"][t]["model"]) if t in rs.get("models", {}) else None,
                  "cena": quotes.get(t, {}).get("price")} for t in tickers}
    return {"profile_osob": prof, "wczesniejsze_deklaracje": prior, "transakcje_insiderow": trades[:20],
            "modele_wyceny": models}


def alert_text(s: dict) -> str:
    a = s["analiza"]
    pl = datetime.fromisoformat(s["published"]).astimezone(config.PL_TZ)
    lines = [f"📡 RADAR · {pl:%d.%m %H:%M} (PL)", f"👤 {a['kto']} ({a['stanowisko']}) · {a['kiedy_i_gdzie']}", "",
             f"❓ Co się wydarzyło? {a['nowa_informacja']}",
             f"💡 Dlaczego ważne dla Twoich inwestycji? {a['wplyw_wartosc_dlugo']['uzasadnienie']}",
             f"⚖️ Wartość czy nastroje? {a['wartosc_czy_nastroje'].upper()} "
             f"(cena krótko: {a['wplyw_cena_krotko']['kierunek']}, wartość długo: {a['wplyw_wartosc_dlugo']['kierunek']})"]
    for c in a["cytaty"][:2]:
        lines += ["", f"„{c['oryginal']}”", f"→ {c['tlumaczenie']}"]
    if not a.get("pelna_tresc"):
        lines += ["", "⚠️ Tylko nagłówek/streszczenie - pełnej wypowiedzi nie zweryfikowano."]
    if a["zmiana_deklaracji"]["czy"] == "tak":
        lines.append(f"🔄 Zmiana wcześniejszych deklaracji: {a['zmiana_deklaracji']['wyjasnienie']}")
    if s.get("wycena"):
        w = s["wycena"]
        lines.append(f"🧮 Propozycja zmiany wyceny: {w['poprzednia_wycena']:.2f} → {w['nowa_wycena']:.2f} USD/akcję "
                     f"(niepewność: {w['niepewnosc']})" if w.get("poprzednia_wycena") and w.get("nowa_wycena") else "")
    lines += ["", f"🔗 {s['url']}", "Analiza AI - nie rekomendacja. Sprawdź źródło."]
    return "\n".join(x for x in lines if x is not None)


def run(now: datetime, rs: dict, deliver, companies: list, calendar: list, quotes: dict, news_titles: list[str]) -> dict:
    status = rs.setdefault("source_status", {})
    for u in collect.SOURCES["unavailable"]:
        status[u["name"]] = f"Niedostępne: {u['reason']}"
    refresh_company_data(rs, companies, now, status)
    people = all_people(rs)
    pidx, cidx = collect.people_index(people), collect.company_index()

    # 1. zbieranie
    news_items, st = collect.from_news(people, PEOPLE["roles"], now)
    status["Agencje prasowe (Google News)"] = st + " - tylko nagłówki"
    items = news_items + collect.from_official_rss(status, [])
    items += collect.from_youtube(people, rs, now, status)
    for t, prs in rs.get("press", {}).items():
        for p in prs:
            items.append(collect.Item(source="SEC 8-K (komunikat spółki)", source_type="komunikat spółki", official=True,
                                      url=p["url"], title=p["title"], text=p["text"], published=f"{p['date']}T12:00:00+00:00",
                                      companies=[t]))
    cutoff = (now - timedelta(hours=36)).isoformat()
    items = [collect.tag(i, pidx, cidx) for i in items if i.published >= cutoff or i.source.startswith("SEC")]
    items = [i for i in items if collect.relevant(i)]
    seen = rs.setdefault("seen", {})
    recent = [(s["id"], s["title"]) for s in rs.get("statements", []) if s["published"] >= (now - timedelta(hours=48)).isoformat()]
    fresh, dups = collect.dedupe(items, seen, recent)
    for it, orig in dups:  # ta sama historia z innego źródła - dopisz jako dodatkowe źródło, bez nowej analizy
        seen[it.id] = now.isoformat()
        for s in rs.get("statements", []):
            if s["id"] == orig and len(s.setdefault("inne_zrodla", [])) < 8:
                s["inne_zrodla"].append({"zrodlo": it.source, "url": it.url, "tytul": it.title})
    collect.enrich_pages(fresh)
    status["RADAR: kandydaci"] = f"OK ({len(fresh)} nowych, {len(dups)} powtórzeń odfiltrowanych)"

    # 2. analiza (z limitem kosztów)
    day = now.astimezone(config.PL_TZ).date().isoformat()
    budget = rs.setdefault("budget", {})
    if budget.get("day") != day:
        budget.update(day=day, used=0)
    per_day = int(os.environ.get("RADAR_MAX_PER_DAY", "60"))
    per_run = int(os.environ.get("RADAR_MAX_PER_RUN", "8"))
    min_conf = int(os.environ.get("RADAR_MIN_CONFIDENCE", "55"))
    fresh.sort(key=lambda i: i.published, reverse=True)  # najnowsze najpierw,
    fresh.sort(key=lambda i: (not i.official, not i.people))  # potem oficjalne i z rozpoznaną osobą
    analyzed = 0
    for it in fresh:
        seen[it.id] = now.isoformat()
        if analyzed >= per_run or budget["used"] >= per_day or not llm.available():
            rs.setdefault("pending_titles", []).append(it.title)
            continue
        a = analyze.analyze(it, context_for(it, rs, people, quotes))
        analyzed += 1
        budget["used"] += 1
        if not a:
            continue
        s = {"id": it.id, "published": it.published, "detected": now.isoformat(), "title": it.title, "url": it.url,
             "source": it.source, "source_type": it.source_type, "official": it.official, "people": it.people,
             "analiza": a}
        tick = next((t for t in a["spolki"] if t in quotes), None)
        if tick:
            sector = next((c.get("sector_etf") for c in config.WATCHLIST if c["ticker"] == tick), None) or "QQQ"
            s["reakcja"] = {"ticker": tick, "sector": sector, "spread_w_chwili_wykrycia": reaction.snapshot_spread(tick)}
        p = a["propozycja_wyceny"]
        if p["czy"] and p["ticker"] in rs.get("models", {}):
            s["wycena"] = valuation.propose(rs["models"][p["ticker"]]["model"], p["zmiany"],
                                            quotes.get(p["ticker"], {}).get("price"), a["nowa_informacja"], p["niepewnosc"])
            if s["wycena"]:
                s["wycena"]["ticker"] = p["ticker"]
        credibility.add_claims(rs.setdefault("claims", []), a, it.id, it.published, it.url)
        for ev in a["zapowiedziane_wydarzenia"]:
            rs.setdefault("announced", []).append({**ev, "zrodlo": it.source, "url": it.url, "spolki": a["spolki"]})
        rs.setdefault("statements", []).insert(0, s)
        if a["istotna"] and a["pewnosc"] >= min_conf:
            similar = [x for x in rs["statements"][1:40] if x.get("alert_sent")
                       and x["detected"] >= (now - timedelta(hours=6)).isoformat()
                       and set(x["analiza"]["spolki"]) & set(a["spolki"])
                       and collect.jaccard(x["analiza"]["nowa_informacja"], a["nowa_informacja"]) >= 0.5]
            if not similar:
                deliver("RADAR", alert_text(s))
                s["alert_sent"] = True
    rs["statements"] = rs.get("statements", [])[:MAX_STATEMENTS]
    rs["claims"] = rs.get("claims", [])[-MAX_CLAIMS:]
    rs["pending_titles"] = rs.get("pending_titles", [])[-50:]
    rs["seen"] = {k: v for k, v in seen.items() if v >= (now - timedelta(days=4)).isoformat()}
    status["RADAR: limit analiz"] = f"{budget['used']}/{per_day} dziś" + ("" if llm.available() else " - brak klucza ANTHROPIC_API_KEY")

    # 3. reakcja rynku (uzupełniana w kolejnych cyklach aż do tygodnia po publikacji)
    for s in rs.get("statements", [])[:60]:
        r = s.get("reakcja")
        if not r or r.get("pomiar", {}).get("kompletne"):
            continue
        t0 = datetime.fromisoformat(s["published"])
        if now - t0 > timedelta(days=12) or now - t0 < timedelta(minutes=20):
            continue
        last = r.get("ostatni_pomiar")
        if last and now - datetime.fromisoformat(last) < (timedelta(hours=1) if now - t0 < timedelta(days=1) else timedelta(hours=12)):
            continue
        r["pomiar"] = reaction.measure(r["ticker"], r["sector"], t0)
        r["ostatni_pomiar"] = now.isoformat()

    # 4. wiarygodność: rozliczanie deklaracji z wynikami (raz dziennie)
    if llm.available() and _stale(rs, "credibility", now):
        due = credibility.due_claims(rs.get("claims", []), day)[:20]
        for o in credibility.evaluate(due, rs.get("facts", {}), news_titles):
            for c in rs["claims"]:
                if c["id"] == o["id"]:
                    c["status"], c["ocena"], c["oceniono"] = o["status"], o["uzasadnienie"], now.isoformat()
        _mark(rs, "credibility", now)

    # 5. wydarzenia: przypomnienia i analiza po wydarzeniu
    rs["announced"] = rs.get("announced", [])[-80:]
    evs = events.scheduled(calendar, rs["announced"], now)
    for e in events.reminders_due(evs, rs.setdefault("reminders_sent", []), now):
        pl = datetime.fromisoformat(e["date"]).astimezone(config.PL_TZ)
        deliver("Przypomnienie", f"⏰ Za chwilę ({pl:%H:%M} czasu PL): {e['title']}\n"
                                 f"{e.get('note', '')}\nŹródło: {e['source']}. Po wydarzeniu przygotuję analizę.")
        rs["reminders_sent"].append(e["id"])
    for e in events.post_due(evs, rs.setdefault("post_done", []), now):
        t0 = (datetime.fromisoformat(e["date"]) - timedelta(hours=2)).isoformat()
        related = [s for s in rs.get("statements", []) if s["published"] >= t0 and (
            "*" in e["companies"] and s["source_type"] == "bank centralny" or set(e["companies"]) & set(s["analiza"]["spolki"]))]
        press = [p for t in e["companies"] for p in rs.get("press", {}).get(t, []) if p["date"] >= t0[:10]]
        if not related and not press:
            if now - datetime.fromisoformat(e["date"]) > timedelta(hours=12):
                rs["post_done"].append(e["id"])
            continue
        res = events.post_analysis(e, {"wypowiedzi": [s["analiza"] for s in related[:10]],
                                       "komunikaty_sec": [{"url": p["url"], "tekst": p["text"][:30000]} for p in press[:2]],
                                       "wczesniejsze_deklaracje": [c for c in rs.get("claims", []) if c["ticker"] in e["companies"]][-15:]})
        if res:
            rs.setdefault("post_analyses", {})[e["id"]] = {"time": now.isoformat(), "event": e["title"], **res}
            deliver("Po wydarzeniu", f"📋 Po wydarzeniu: {e['title']}\n\n❓ {res['co_sie_wydarzylo']}\n"
                                     f"💡 {res['dlaczego_wazne']}\n⚖️ {res['wartosc_czy_nastroje'].upper()}\n"
                                     f"🔁 Zgodność z deklaracjami: {res['zgodnosc_z_wczesniejszymi_deklaracjami']}")
        rs["post_done"].append(e["id"])
    rs["reminders_sent"], rs["post_done"] = rs["reminders_sent"][-200:], rs["post_done"][-200:]
    rs["events"] = evs
    return rs


def export(rs: dict, path: Path, now: datetime) -> None:
    people = all_people(rs)
    trades = [t for ts in rs.get("trades", {}).values() for t in ts]
    profiles = []
    for p in people:
        summ = credibility.person_summary(p["name"], rs.get("claims", []), rs.get("statements", []), trades)
        n_stmt = sum(1 for s in rs.get("statements", []) if s["analiza"]["kto"] == p["name"] or p["name"] in s["people"])
        profiles.append({**p, "wypowiedzi": n_stmt, **summ})
    data = {
        "generated_at": now.isoformat(),
        "sources": rs.get("source_status", {}),
        "statements": rs.get("statements", []),
        "people": profiles,
        "roles": PEOPLE["roles"],
        "claims": rs.get("claims", []),
        "facts": rs.get("facts", {}),
        "relations": rs.get("relations", {}),
        "models": {t: {**m, "wycena_na_akcje": valuation.per_share(m["model"])} for t, m in rs.get("models", {}).items()},
        "events": rs.get("events", []),
        "post_analyses": rs.get("post_analyses", {}),
        "pending_titles": rs.get("pending_titles", []),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
