"""Jeden cykl agenta (uruchamiany co 15 min):
1. skan newsów i cen -> alert, jeśli istotne,
2. odprawa, jeśli nadeszła jej pora (08:00, 13:00, 15:15, 16:00, 22:15 czasu PL, dni sesyjne NYSE),
3. eksport danych JSON dla aplikacji webowej.
Wolniej zmieniające się dane (SEC, fundamenty, stopy, kalendarz) są odświeżane rzadziej i trzymane w stanie.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

from . import (briefing, calendar_events, charlie, config, decision, fundamentals, llm, market, news, outbox, plan, price_alerts,
               scanner, sec, value_alerts, volatility, world)
from .radar import run as radar

log = logging.getLogger(__name__)
REFRESH = {"rates": timedelta(hours=1), "companies": timedelta(hours=1), "calendar": timedelta(hours=6)}
MAX_ALERTS, MAX_BRIEFINGS = 60, 15


def is_session(d) -> bool:
    try:
        import exchange_calendars as xc
        return bool(xc.get_calendar("XNYS").is_session(d.isoformat()))
    except Exception:
        return d.weekday() < 5


def due_slot(now: datetime, sent: list[str]) -> tuple[str, str, str] | None:
    """Slot odprawy do wysłania: jego godzina minęła < 90 min temu i jeszcze go dziś nie wysłano."""
    pl = now.astimezone(config.PL_TZ)
    if pl.weekday() >= 5:
        return None
    session = is_session(pl.date())
    for hhmm, key, title in config._briefing_times(config.BRIEFING_SLOTS):   # godziny z .env czytane na bieżąco
        h, m = map(int, hhmm.split(":"))
        start = pl.replace(hour=h, minute=m, second=0, microsecond=0)
        sid = f"{pl.date()}-{key}"
        if start <= pl < start + timedelta(minutes=90) and sid not in sent:
            if not session and key != "morning":
                continue  # dzień bez sesji w USA: tylko raport poranny
            return sid, key, title
    return None


def _stale(state: dict, name: str, now: datetime) -> bool:
    ts = state.get("refreshed", {}).get(name)
    return not ts or now - datetime.fromisoformat(ts) > REFRESH[name]


def refresh_slow(state: dict, now: datetime, force: bool = False) -> None:
    state.setdefault("refreshed", {})
    status = state.setdefault("source_status", {})
    if force or _stale(state, "rates", now):
        rates = market.fetch_rates()
        status["FRED (stopy, makro)"] = f"OK ({len(rates)})" if rates else "Błąd / brak danych"
        if rates:
            state["rates"] = rates
        state["refreshed"]["rates"] = now.isoformat()
    if force or _stale(state, "companies", now):
        companies = []
        try:
            tmap = sec.ticker_map()
            status["SEC EDGAR"] = "OK"
        except Exception as exc:
            tmap = None
            status["SEC EDGAR"] = f"Błąd: {exc}"
        for c in config.WATCHLIST:
            ident = (sec.identity_and_filings(c["ticker"], tmap, c["name"]) if tmap is not None else
                     {"verified": False, "status": "SEC EDGAR niedostępny - brak zweryfikowanych danych", "filings": []})
            companies.append({**c, "identity": ident, "fundamentals": fundamentals.fetch(c["ticker"]),
                              "history": fundamentals.history(c["ticker"])})
        state["companies"] = companies
        state["refreshed"]["companies"] = now.isoformat()
    if force or _stale(state, "calendar", now):
        events, cal_status = calendar_events.fetch_calendar(
            now, list(dict.fromkeys([c["ticker"] for c in config.WATCHLIST] + world.stock_tickers())))
        status.update(cal_status)
        if events:
            state["calendar"] = events
        state["refreshed"]["calendar"] = now.isoformat()


def us_session(now: datetime) -> dict:
    """Godziny dzisiejszej sesji w USA (NYSE/Nasdaq) z kalendarza giełdowego, w tym święta i skrócone dni."""
    try:
        import exchange_calendars as xc
        cal = xc.get_calendar("XNYS")
        day = now.astimezone(config.NY_TZ).date().isoformat()
        if not cal.is_session(day):
            return {"date": day, "is_session": False}
        return {"date": day, "is_session": True, "open": cal.session_open(day).isoformat(),
                "close": cal.session_close(day).isoformat()}
    except Exception as exc:
        log.warning("Kalendarz sesji: %s", exc)
        return {}


def briefing_payload(now, quotes, state, news_by_section) -> dict:
    pl_today = now.astimezone(config.PL_TZ).date().isoformat()
    week = (now + timedelta(days=7)).isoformat()[:10]
    return {
        "czas_pl": now.astimezone(config.PL_TZ).strftime("%Y-%m-%d %H:%M"),
        "notowania": {t: {k: q.get(k) for k in ("name", "price", "change_pct", "as_of")} for t, q in quotes.items()},
        "stopy_i_makro": state.get("rates", {}),
        "kalendarz_7_dni": [e for e in state.get("calendar", []) if pl_today <= e["date"][:10] <= week],
        "spolki": [{"ticker": c["ticker"], "tozsamosc": c["identity"].get("status"),
                    "ostatnie_dokumenty_sec": c["identity"].get("filings", [])[:5],
                    "fundamenty": {k: c["fundamentals"].get(k) for k in (
                        "price", "pre_market", "post_market", "market_cap", "revenue", "revenue_growth",
                        "fcf", "pe", "ev_revenue", "analyst_rating", "target_mean", "reverse_dcf")}}
                   for c in state.get("companies", [])],
        "newsy": {s: [{"tytul": i.title, "zrodlo": i.source, "czas": i.published} for i in items[:10]]
                  for s, items in news_by_section.items()},
        "swiat_technologii": world.digest(state),
        "silnik_decyzyjny": {**state.get("decision_summary", {}),
                             "uwaga": "Nie szukaj powodu do inwestowania. Jeśli nie ma okazji warunkowych, powiedz wprost, "
                                      "że dziś najlepszą decyzją jest brak działania."},
        "ranking_zmiennosci": {"spolki": state.get("volatility_rank", []),
                               "uwaga": "Sytuacje do analizy, nie rekomendacje. Amplituda to nie osiągalny zysk; "
                                        "test historyczny zakłada koszt 0,5% i niczego nie gwarantuje."},
        "ostatnie_alerty": [a["text"][:500] for a in state.get("alerts", [])[:5]],
        "radar_wypowiedzi": [{k: s["analiza"][k] for k in ("kto", "nowa_informacja", "wartosc_czy_nastroje")}
                             for s in state.get("radar", {}).get("statements", [])[:8] if s["analiza"]["istotna"]],
    }


def export(path: Path, now: datetime, quotes: dict, news_by_section: dict, state: dict) -> None:
    official = {"Federal Reserve Board - All Press Releases"}
    data = {
        "meta": {"generated_at": now.isoformat(), "timezone": "Europe/Warsaw",
                 "sources": state.get("source_status", {}),
                 "zasada": "Prawdziwość informacji jest ważniejsza niż atrakcyjność prognozy."},
        "quotes": quotes,
        "rates": state.get("rates", {}),
        "news": [{**i.to_dict(), "verification": "oficjalne źródło" if i.source in official
                  else "agregator - niezweryfikowane"} for items in news_by_section.values() for i in items],
        "calendar": state.get("calendar", []),
        "explainers": calendar_events.EXPLAINERS,
        "companies": state.get("companies", []),
        "briefings": state.get("briefings", []),
        "alerts": state.get("alerts", []),
        "world": state.get("world"),
        "plan": plan.load(),
        "session": us_session(now),
        "last_signal": state.get("scan", {}).get("last_signal"),
        "notifications": outbox.default().history() if outbox.default() else None,
        "price_rules": {"steps": price_alerts.steps(), "rules": [price_alerts.describe(r) for r in price_alerts.load()["rules"]]},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")


def run(now: datetime, state: dict, deliver, data_path: Path, force_slot: str | None = None,
        force_scan: bool = False) -> dict:
    news_by_section = news.fetch_all(now)
    quotes = market.fetch_quotes()
    if quotes:
        state["last_quotes"] = quotes
    state["source_status"] = {**state.get("source_status", {}),
                              "Notowania (Yahoo Finance)": f"OK ({len(quotes)})" if quotes else "Błąd / brak danych",
                              "Newsy (RSS)": f"OK ({sum(len(v) for v in news_by_section.values())})"}

    # 1. skaner
    if force_scan or scanner.scan_window(now):
        alert, state["scan"] = scanner.run_scan(now, news_by_section, quotes, state.get("scan", {}))
        if alert:
            sg = state["scan"].get("last_signal") or {}
            material = sg.get("wartosc_czy_nastroje") in ("wartość firmy", "oba") and (sg.get("pewnosc") or 0) >= 75
            first = next((x.get("ticker") for x in sg.get("spolki", []) if x.get("ticker") in plan.known_tickers()), None)
            deliver("ALERT rynkowy", alert, priority=outbox.CRIT if material else outbox.WARN,
                    link=outbox.link(ticker=first) if first else outbox.link("alerty"), short=sg.get("co_sie_wydarzylo"))
            state["alerts"] = ([{"time": now.isoformat(), "text": alert,
                                 "signal": state["scan"].get("last_signal")}] + state.get("alerts", []))[:MAX_ALERTS]

    # 1b. plan kupna użytkownika i progi spadku od szczytu (działają całą dobę, bez AI)
    try:
        world.update(now, state, chart_dir=data_path.parent / "charts")
        merged = {**world.quotes(state), **quotes}
        for subject, text in plan.check(now, merged, state):
            deliver(subject, text, link=outbox.link(ticker=subject.replace("Poziom kupna: ", "").split(":")[0].split()[0]))
            state["alerts"] = ([{"time": now.isoformat(), "text": text, "signal": None}] + state.get("alerts", []))[:MAX_ALERTS]
        notes = price_alerts.check(now, merged, state, data_path.parent / "charts", us_session(now), ai=llm.available())
        notes += value_alerts.check_value(now, state, merged) + value_alerts.check_events(now, state)
        notes += volatility.update(now, state, data_path.parent / "charts", data_path.with_name("volatility.json"))
        notes += decision.update(now, state, data_path.with_name("volatility.json"), data_path.with_name("decisions.json"),
                                 merged, data_path.parent / "charts")
        for a in notes:
            deliver(a["subject"], a["text"], priority=a["priority"], link=a["link"])
            state["alerts"] = ([{"time": now.isoformat(), "text": a["text"], "signal": None, "priority": a["priority"]}]
                               + state.get("alerts", []))[:MAX_ALERTS]
        # etap drugi: pogłębiona analiza ruchów ceny zgłoszonych wcześniej (także przez ceny na żywo)
        for p in (price_alerts.take_pending() if llm.available() else []):
            d1, d2 = (now - timedelta(days=3)).date().isoformat(), now.date().isoformat()
            text = charlie.explain_range(p["ticker"], d1, d2, {"zmiana_proc": p["pct"], "okres": p["okres"], "zgloszono": p["time"]}, state)
            deliver(f"Analiza {p['ticker']}: {p['pct']:+.1f}%",
                    f"🔎 Etap 2 z 2: analiza ruchu {p['ticker']} ({p['pct']:+.1f}%)\n\n{text}\n\nTo analiza, nie rekomendacja.",
                    priority=outbox.INFO, link=outbox.link(ticker=p["ticker"]))
    except Exception as exc:
        log.exception("Plan kupna: %s", exc)

    # 2. odprawa (radar dostarcza do niej ostatnie istotne wypowiedzi)
    slot = due_slot(now, state.get("sent_slots", []))
    if force_slot:
        slot = (f"{now.date()}-{force_slot}-manual", force_slot,
                next(t for _, k, t in config.BRIEFING_SLOTS if k == force_slot))
    refresh_slow(state, now, force=bool(slot) and _stale(state, "companies", now))
    if slot:
        sid, key, title = slot
        prev = (state.get("briefings") or [{}])[0].get("content")
        content = briefing.generate(key, briefing_payload(now, quotes, state, news_by_section), prev)
        when = now.astimezone(config.PL_TZ).strftime("%d.%m %H:%M")
        text = briefing.to_text(title, when, content, quotes)
        deliver(f"{title} - {when}", text, priority=outbox.INFO, link=outbox.link(),
                short=(content.get("glos") or {}).get("s60") if isinstance(content, dict) else None)
        state["briefings"] = ([{"id": sid, "slot": key, "title": title, "time": now.isoformat(),
                                "content": content, "text": text}] + state.get("briefings", []))[:MAX_BRIEFINGS]
        state["sent_slots"] = (state.get("sent_slots", []) + [sid])[-30:]

    # 3. RADAR wypowiedzi (błąd radaru nie może zatrzymać reszty)
    try:
        rs = radar.run(now, state.setdefault("radar", {}), deliver, state.get("companies", []), state.get("calendar", []),
                       quotes, [i.title for items in news_by_section.values() for i in items])
        radar.export(rs, data_path.with_name("radar.json"), now)
    except Exception as exc:
        log.exception("RADAR: %s", exc)
        state.setdefault("source_status", {})["RADAR"] = f"Błąd: {str(exc)[:100]}"

    # 4. eksport dla aplikacji
    if outbox.default():
        outbox.default().flush()      # ponów wysyłki, które wcześniej się nie udały
    export(data_path, now, quotes, news_by_section, state)
    return state
