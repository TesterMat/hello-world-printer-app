from datetime import datetime, timezone

from market_reporter import news, notify, report, market
from market_reporter.__main__ import auto_mode

NOW = datetime(2026, 12, 9, 15, 30, tzinfo=timezone.utc)  # 10:30 NY

RSS = """<?xml version="1.0"?><rss version="2.0"><channel><title>Feed</title>
<item><title>Anthropic raises new funding - Reuters</title><link>http://a</link>
<pubDate>Wed, 09 Dec 2026 14:00:00 GMT</pubDate></item>
<item><title>Old story - CNBC</title><link>http://b</link>
<pubDate>Mon, 01 Dec 2026 14:00:00 GMT</pubDate></item>
</channel></rss>"""

QUOTES = {
    "^GSPC": {"group": "Indeksy", "name": "S&P 500", "price": 6100.0, "prev_close": 6000.0, "change_pct": 1.6667},
    "NVDA": {"group": "Anthropic i ekosystem", "name": "Nvidia", "price": 200.0, "prev_close": 210.0, "change_pct": -4.76},
}


def test_auto_mode():
    assert auto_mode(datetime(2026, 12, 9, 13, 35, tzinfo=timezone.utc)) == "premarket"  # 8:35 NY
    assert auto_mode(NOW) == "intraday"
    assert auto_mode(datetime(2026, 12, 9, 21, 35, tzinfo=timezone.utc)) == "close"  # 16:35 NY
    assert auto_mode(datetime(2026, 12, 9, 23, 0, tzinfo=timezone.utc)) is None
    assert auto_mode(datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)) is None  # sobota


def test_parse_feed_filters_old_and_splits_source():
    items = news.parse_feed("Anthropic", RSS, NOW)
    assert len(items) == 1
    assert items[0].title == "Anthropic raises new funding"
    assert items[0].source == "Reuters"


def test_changes_only_new_news_and_moves():
    items = {"Anthropic": news.parse_feed("Anthropic", RSS, NOW)}
    prev = {"day": "2026-12-09", "time": "x", "quotes": {"^GSPC": 6000.0}, "seen_news": []}
    ch = report.compute_changes("intraday", QUOTES, items, prev, "2026-12-09")
    assert round(ch["moves_since_last"]["^GSPC"], 3) == 1.667
    assert len(ch["new_news"]["Anthropic"]) == 1
    snap = report.build_snapshot(NOW, "intraday", QUOTES, {}, items, prev)
    ch2 = report.compute_changes("intraday", QUOTES, items, snap, "2026-12-09")
    assert ch2["new_news"]["Anthropic"] == []
    assert snap["day_start_quotes"]["^GSPC"] == 6100.0


def test_render_contains_key_parts():
    items = {"Anthropic": news.parse_feed("Anthropic", RSS, NOW)}
    ch = report.compute_changes("premarket", QUOTES, items, {}, "2026-12-09")
    rates = {"DFF": {"name": "Fed Funds", "date": "2026-12-08", "value": 3.6, "prev": 3.6}}
    txt = report.render_text("premarket", NOW, QUOTES, rates, ch, "Analiza testowa")
    assert "przed otwarciem" in txt and "Anthropic raises new funding" in txt
    assert "▼ -4.76%" in txt and "Fed Funds: 3.60" in txt
    html_body = report.render_html("premarket", NOW, QUOTES, rates, ch, None)
    assert "<a href='http://a'>" in html_body


def test_fred_parse_and_chunk():
    assert market.parse_fred_csv("DATE,DFF\n2026-12-07,3.62\n2026-12-08,.\n2026-12-08,3.58\n") == ("2026-12-08", 3.58, 3.62)
    parts = notify.chunk("a" * 50 + "\n" + "b" * 30, limit=40)
    assert all(len(p) <= 40 for p in parts) and "".join(parts) == "a" * 50 + "\n" + "b" * 30


def test_scanner_first_run_then_price_trigger(monkeypatch):
    from market_reporter import scanner
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    items = {"Anthropic": news.parse_feed("Anthropic", RSS, NOW)}
    alert, state = scanner.run_scan(NOW, items, QUOTES, {})
    assert alert is None and state["quotes"]["^GSPC"] == 6100.0
    # brak zmian -> brak alertu
    alert, state = scanner.run_scan(NOW, items, QUOTES, state)
    assert alert is None
    # spadek S&P o 1% w 15 min -> alert z reguły cenowej
    q2 = {k: dict(v) for k, v in QUOTES.items()}
    q2["^GSPC"]["price"] = 6039.0
    alert, _ = scanner.run_scan(NOW, items, q2, state)
    assert alert and "S&P 500: ▼ -1.00%" in alert


def test_scanner_ai_signal_gating(monkeypatch):
    from market_reporter import scanner
    state = {"time": "x", "seen": {}, "quotes": {}}
    items = {"Anthropic": news.parse_feed("Anthropic", RSS, NOW)}
    sig = {"istotny": True, "pewnosc": 70, "co_sie_wydarzylo": "Anthropic pozyskał finansowanie (Reuters).",
           "dlaczego_wazne": "Więcej gotówki na rozwój.", "wartosc_czy_nastroje": "oba",
           "kierunek_ceny": "wzrost", "spolki": [{"ticker": "AMZN", "kierunek": "wzrost", "dlaczego": "inwestor"}],
           "argumenty_przeciwne": "Może być już w cenie.", "do_potwierdzenia": "Komunikat IR.",
           "zrodla": ["Anthropic raises new funding - Reuters"]}
    monkeypatch.setattr(scanner, "ai_signal", lambda *a: sig)
    alert, _ = scanner.run_scan(NOW, items, QUOTES, state)
    assert "Co się wydarzyło? Anthropic pozyskał" in alert and "pewność 70%" in alert and "OBA" in alert
    monkeypatch.setattr(scanner, "ai_signal", lambda *a: {**sig, "pewnosc": 40})
    alert, _ = scanner.run_scan(NOW, items, QUOTES, state)
    assert alert is None


def test_level_triggers_fire_once():
    from market_reporter import scanner
    wl = [{"ticker": "NVDA", "name": "Nvidia", "alerts": {"above": None, "below": 205}}]
    assert scanner.level_triggers(QUOTES, {"NVDA": 210.0}, wl)  # 210 -> 200: przejście w dół
    assert not scanner.level_triggers(QUOTES, {"NVDA": 201.0}, wl)  # już poniżej - bez powtórki


def test_reverse_dcf_roundtrip():
    from market_reporter import fundamentals as f
    ev = f.dcf_value(100.0, 0.15)
    assert abs(f.reverse_dcf(ev, 100.0) - 0.15) < 1e-6
    assert f.reverse_dcf(ev, -5) is None


def test_fred_yoy():
    rows = "DATE,CPI\n" + "\n".join(f"2025-{m:02d}-01,{100 + m}" for m in range(1, 13)) + "\n2026-01-01,113.3\n"
    date, val, _ = market.parse_fred_csv(rows, yoy=True)
    assert date == "2026-01-01" and round(val, 2) == 12.18


def test_due_slot(monkeypatch):
    from market_reporter import cycle
    monkeypatch.setattr(cycle, "is_session", lambda d: True)
    t = datetime(2026, 12, 9, 14, 20, tzinfo=timezone.utc)  # 15:20 PL
    sid, key, _ = cycle.due_slot(t, [])
    assert key == "prep"
    assert cycle.due_slot(t, [sid]) is None
    monkeypatch.setattr(cycle, "is_session", lambda d: False)
    assert cycle.due_slot(t, []) is None


def test_ics_parse(monkeypatch):
    from market_reporter import calendar_events as ce
    ics = "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;TZID=US-Eastern:20261210T083000\r\nSUMMARY:Consumer Price Index for November 2026\r\nEND:VEVENT\r\nEND:VCALENDAR"

    class R:
        def read(self):
            return ics.encode()
    monkeypatch.setattr(ce.urllib.request, "urlopen", lambda *a, **k: R())
    ev = ce._ics_events("https://example.invalid", NOW)
    assert ev[0]["type"] == "cpi" and ev[0]["date"].startswith("2026-12-10T14:30")


def test_daemon_env_gap_and_loop(tmp_path, monkeypatch):
    from datetime import timedelta
    from market_reporter import daemon
    env = tmp_path / ".env"
    env.write_text('# komentarz\nRI_TEST_A="abc"\nRI_TEST_B=\nRI_TEST_C=x=y\n')
    monkeypatch.delenv("RI_TEST_A", raising=False)
    monkeypatch.delenv("RI_TEST_C", raising=False)
    assert daemon.load_env(env) == 2
    import os
    assert os.environ["RI_TEST_A"] == "abc" and os.environ["RI_TEST_C"] == "x=y"
    monkeypatch.delenv("RI_TEST_A")
    monkeypatch.delenv("RI_TEST_C")

    t0 = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    assert daemon.gap_note((t0 - timedelta(minutes=12)).isoformat(), t0, 10) is None
    assert "5.0 h" in daemon.gap_note((t0 - timedelta(hours=5)).isoformat(), t0, 10)

    sent, calls = [], []

    def cyc(now, state):
        calls.append(now)
        if len(calls) <= 3:
            raise RuntimeError("brak sieci")
        return {**state, "ok": True}

    daemon.loop(cyc, lambda s, t: sent.append(s), tmp_path / "s.json", 10, max_cycles=4, sleep=lambda s: None, clock=lambda: t0)
    assert len(calls) == 4  # błędy nie zatrzymują pętli
    assert sent == ["Agent wystartował", "Agent ma problem", "Agent znów działa"]
    assert report.load_state(tmp_path / "s.json")["ok"] is True


def test_charlie_and_telegram(monkeypatch):
    from market_reporter import charlie, scanner, telegram_bot
    assert charlie.parse_command("/krotko Co z NVDA?") == ("krotko", "Co z NVDA?")
    assert charlie.parse_command("/pełny") == ("pelny", "")
    assert charlie.parse_command("Dlaczego spada?") == ("normalnie", "Dlaczego spada?")

    state = {"last_quotes": {"NVDA": {"name": "Nvidia", "price": 150.0, "change_pct": -3.0, "as_of": "x"}},
             "companies": [{"ticker": "NVDA", "name": "Nvidia", "identity": {"verified": True, "filings": []}, "fundamentals": {"price": 150}}],
             "alerts": [{"time": "t", "text": "alert"}], "radar": {}}
    ctx = charlie.build_context(state)
    assert '"NVDA"' in ctx and "150.0" in ctx

    seen = {}
    monkeypatch.setattr(charlie.llm, "available", lambda: True)
    monkeypatch.setattr(charlie.llm, "text", lambda system, content, effort="medium": seen.update(c=content, e=effort) or "odp")
    assert charlie.answer("/krotko co z NVDA?", state, b"\\xff\\xd8img") == "odp"
    assert seen["c"][0]["type"] == "image" and seen["c"][0]["source"]["media_type"] == "image/jpeg" and seen["e"] == "low"
    assert "PYTANIE UŻYTKOWNIKA: co z NVDA?" in seen["c"][1]["text"]
    assert "za duży" in charlie.answer("x", state, b"0" * (charlie.MAX_IMAGE_BYTES + 1))
    monkeypatch.setattr(charlie.llm, "text", lambda *a, **k: None)
    assert "Nie udało się" in charlie.answer("pytanie", state)

    up = {"message": {"chat": {"id": 42}, "caption": "co to?", "photo": [{"file_id": "a", "width": 90}, {"file_id": "b", "width": 800}]}}
    assert telegram_bot.extract(up, "42") == {"text": "co to?", "file_id": "b", "media_type": "image/jpeg"}
    assert telegram_bot.extract(up, "999") is None  # obcy czat - ignorujemy
    assert telegram_bot.extract({"message": {"chat": {"id": 42}, "sticker": {}}}, "42") is None
    assert "Charlie" in telegram_bot.handle({"text": "/start", "file_id": None}, dict, "tok")
    assert "Ostatni cykl" in telegram_bot.handle({"text": "/status", "file_id": None}, lambda: {"daemon_last_cycle": "dziś"}, "tok")
    monkeypatch.setattr(charlie, "answer", lambda q, st, img, mt: f"{q}|{img!r}")
    assert telegram_bot.handle({"text": "hej", "file_id": "f1"}, dict, "tok", fetch=lambda t, f: b"IMG") == "hej|b'IMG'"

    sig = {"co_sie_wydarzylo": "a", "dlaczego_wazne": "b", "wartosc_czy_nastroje": "oba", "kierunek_ceny": "wzrost", "pewnosc": 60,
           "spolki": [], "argumenty_przeciwne": "c", "do_potwierdzenia": "d", "zrodla": [],
           "filary": {"polityka": "", "kapital": "", "technologia": "nowy model", "ekonomia": "", "psychologia": ""},
           "kontrakt": {"rodzaj": "umowa ramowa", "strony": "X i Y", "wartosc": "10 mld USD", "czego_nie_wiemy": "część gwarantowana"}}
    txt = scanner.render_alert(datetime(2026, 12, 9, 12, tzinfo=timezone.utc), sig, [], {}, [])
    assert "Technologia: nowy model" in txt and "Polityka" not in txt
    assert "Kontrakt (umowa ramowa): X i Y, 10 mld USD" in txt and "to nie zysk" in txt


def test_buy_plan_and_drop_alerts(tmp_path, monkeypatch):
    from market_reporter import plan, telegram_bot
    monkeypatch.setenv("RI_PLAN_FILE", str(tmp_path / "plan.json"))
    now = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)
    quotes = {"ANT": {"price": 125.0, "change_pct": -1.0}, "USDPLN=X": {"price": 4.0}}

    assert "pusty" in plan.command("/plan", quotes, now)
    assert plan.command("co z ANT?", quotes, now) is None           # zwykłe pytanie idzie do Charliego
    assert "Nie śledzę" in plan.command("/kup XYZ 10", quotes, now)
    assert "Nie rozumiem ceny" in plan.command("/kup ANT abc", quotes, now)
    r = plan.command("/kup ant 110 10000", quotes, now)
    assert "ANT spadnie do 110.00" in r and "12.0% spadku" in r
    assert "ANT ≤ 110.00 USD, 10000 zł" in plan.command("/plan", quotes, now)
    assert telegram_bot.handle({"text": "/plan", "file_id": None}, lambda: {"last_quotes": quotes}, "tok").startswith("Twój plan")

    state = {"companies": [{"ticker": "ANT", "history": [{"d": "2026-11-20", "c": 150.0}]}],
             "alerts": [{"time": now.isoformat(), "text": "x",
                         "signal": {"spolki": [{"ticker": "ANT"}], "wartosc_czy_nastroje": "wartość firmy", "co_sie_wydarzylo": "Utrata klienta"}}]}
    assert plan.check(now, quotes, state) == []                     # 125 > 110; pierwszy pomiar spadków bez alertu
    assert state["drops"]["ANT"] == {"peak": 150.0, "fired": [10]}

    quotes["ANT"] = {"price": 109.0, "change_pct": -6.0}
    alerts = plan.check(now, quotes, state)
    buy = next(t for s, t in alerts if s.startswith("Poziom kupna"))
    assert "TWÓJ POZIOM KUPNA: ANT" in buy and "Kurs 109.00 USD, Twój poziom 110.00" in buy
    assert "10000 zł ≈ 22.94 akcji" in buy and "-27% od szczytu" in buy
    assert "mogły zmienić WARTOŚĆ" in buy and "Utrata klienta" in buy and "nie rekomendacja" in buy
    assert any(s == "ANT: -20% od szczytu" for s, _ in alerts)

    assert plan.check(now, quotes, state) == []                     # bez powtórek
    quotes["ANT"]["price"] = 112.0
    assert plan.check(now, quotes, state) == [] and plan.load()[0]["armed"] is False   # za mało, by uzbroić ponownie
    quotes["ANT"]["price"] = 114.0
    plan.check(now, quotes, state)
    assert plan.load()[0]["armed"] is True
    quotes["ANT"]["price"] = 108.0
    state["alerts"] = []
    again = plan.check(now, quotes, state)
    assert len(again) == 1 and "Nie znalazłem nowych informacji o fundamentach" in again[0][1]

    assert "Usunięto" in plan.command("/usun ANT 110", quotes, now) and plan.load() == []


def test_market_data_providers(monkeypatch):
    from datetime import datetime, timezone

    from market_reporter import providers

    for k in ("ALPACA_KEY_ID", "ALPACA_SECRET_KEY", "TWELVEDATA_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert providers.active() is None
    assert providers.quotes(["NVDA"]) == {} and providers.weekly("NVDA") == []
    assert providers.supported(["NVDA", "^GSPC", "BTC-USD", "ES=F", "BRK.B"]) == ["NVDA", "BRK.B"]

    monkeypatch.setenv("ALPACA_KEY_ID", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")
    seen = []

    def get(url, headers=None):
        seen.append((url, headers))
        if "snapshots" in url:
            return {"NVDA": {"latestTrade": {"p": 110.5, "t": "2026-12-10T15:00:00Z"},
                             "prevDailyBar": {"c": 100.0}}, "AMD": {"latestTrade": {}}}
        return {"bars": {"NVDA": [{"t": "2026-01-05T05:00:00Z", "c": 90.0}, {"t": "2026-01-12T05:00:00Z", "c": 0}]}}

    q = providers.quotes(["NVDA", "AMD", "^GSPC"], get=get)
    assert q == {"NVDA": {"price": 110.5, "prev_close": 100.0, "as_of": "2026-12-10T15:00:00Z",
                          "source": "Alpaca (IEX, czas rzeczywisty)"}}
    assert "%5EGSPC" not in seen[0][0] and seen[0][1]["APCA-API-KEY-ID"] == "k"
    assert providers.weekly("NVDA", get=get, now=datetime(2026, 12, 10, tzinfo=timezone.utc)) == [
        {"d": "2026-01-05", "c": 90.0}]
    assert providers.weekly("^GSPC", get=get) == []

    def boom(url, headers=None):
        raise OSError("sieć")
    assert providers.quotes(["NVDA"], get=boom) == {}

    monkeypatch.delenv("ALPACA_KEY_ID")
    monkeypatch.setenv("TWELVEDATA_API_KEY", "t")
    providers._cache.update(at=0.0, quotes={})
    calls = []

    def get12(url, headers=None):
        calls.append(url)
        if "time_series" in url:
            return {"status": "ok", "values": [{"datetime": "2026-12-07", "close": "111"},
                                               {"datetime": "2026-11-30", "close": "105.5"}]}
        return {"symbol": "NVDA", "close": "110.25", "previous_close": "108", "datetime": "2026-12-10"}

    assert providers.quotes(["NVDA"], get=get12)["NVDA"]["price"] == 110.25
    providers.quotes(["NVDA"], get=get12)  # drugi odczyt z pamięci - oszczędza dobowy limit
    assert len(calls) == 1
    assert [r["d"] for r in providers.weekly("NVDA", get=get12)] == ["2026-11-30", "2026-12-07"]
    assert providers.parse_twelve_series({"status": "error", "message": "x"}) == []


def test_live_prices_and_instant_buy_level(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timezone

    from market_reporter import config, live, plan

    monkeypatch.setenv("RI_PLAN_FILE", str(tmp_path / "plan.json"))
    monkeypatch.setenv("RI_PRICE_ALERTS_FILE", str(tmp_path / "pa.json"))
    monkeypatch.setenv("ALPACA_KEY_ID", "k")
    monkeypatch.setenv("ALPACA_SECRET_KEY", "s")
    assert live.enabled() and live.interval() == 1.0
    monkeypatch.setenv("LIVE_INTERVAL_SEC", "0.1")
    assert live.interval() == 1.0  # nie szybciej niż raz na sekundę
    t = config.WATCHLIST[0]["ticker"]
    plan.save([{"ticker": t, "cena": 110.0, "armed": True}])
    prices = iter([120.0, 109.5, 109.0])
    sent, now = [], datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)

    def fetch(tickers):
        assert t in tickers
        return {t: {"price": next(prices), "prev_close": 125.0, "as_of": "x", "source": "Alpaca (IEX, czas rzeczywisty)"}}

    out = tmp_path / "data" / "live.json"
    live.run(out, lambda: {"last_quotes": {"USDPLN=X": {"price": 4.0}}}, lambda s, x, **k: sent.append((s, x)),
             fetch=fetch, sleep=lambda s: None, clock=lambda: now, max_ticks=3)
    moves = [m for m in sent if m[0].startswith("Cena ")]
    sent = [m for m in sent if m[0].startswith("Poziom kupna")]
    assert len(moves) == 2 and "Przyczyna: nieustalona" in moves[0][1]        # -4% i -12% od zamknięcia, bez powtórek
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert [p[1] for p in doc["tickers"][t]["points"]] == [120.0, 109.5, 109.0]
    assert round(doc["tickers"][t]["change_pct"], 1) == -12.8
    assert len(sent) == 1 and "109.50" in sent[0][1] and "Cena na żywo" in sent[0][1]  # jeden alert, nie co sekundę
    monkeypatch.delenv("ALPACA_KEY_ID")
    assert not live.enabled()


def test_world_view_and_foreign_buy_level(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from market_reporter import plan, world

    uni = world.universe()
    assert len({c["ticker"] for c in uni}) == len(uni) and {"Europa", "Azja", "ETF"} <= {c["region"] for c in uni}
    assert {"Cyberbezpieczeństwo", "Półprzewodniki", "Mikrokontrolery i układy analogowe"} <= {c["sector"] for c in uni}
    assert "SMH" not in world.stock_tickers() and "CRWD" in world.stock_tickers()
    assert world.currency("SAP.DE") == "EUR" and world.currency("2330.TW") == "TWD" and world.currency("NVDA") == "USD"
    s = world.summarize([(f"d{i}", 100.0 + i) for i in range(30)] + [("last", 90.0)])
    assert s["peak"] == 129.0 and round(s["from_peak"], 1) == -30.2 and round(s["change_pct"], 1) == -30.2
    assert round(s["change_1m"], 2) == round((90 / 109 - 1) * 100, 2) and world.summarize([]) is None

    now, state, calls = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc), {}, []

    def fetcher():
        calls.append(1)
        return [{"ticker": "SAP.DE", "name": "SAP", "country": "Niemcy", "region": "Europa", "currency": "EUR",
                 "sector": "Oprogramowanie i chmura",
                 "price": 178.0, "change_pct": -4.0, "change_1m": -9.0, "peak": 250.0, "from_peak": -28.8, "as_of": "x"}], ["XXX"], {
                     "SAP.DE": [["2026-12-09", 185.0, 186.0, 177.0, 178.0, 1000]]}
    world.update(now, state, fetcher, chart_dir=tmp_path / "charts")
    import json
    chart = json.loads((tmp_path / "charts" / "SAP.DE.json").read_text(encoding="utf-8"))
    assert chart["currency"] == "EUR" and chart["candles"][0][4] == 178.0
    d = world.digest(state)
    assert d["sektory_srednia_zmiana_dzien_proc"] == {"Oprogramowanie i chmura": -4.0} and d["najwieksze_spadki"][0]["ticker"] == "SAP.DE"
    world.update(now + timedelta(minutes=10), state, fetcher)   # za wcześnie na odświeżenie
    assert len(calls) == 1 and state["world"]["missing"] == ["XXX"]
    world.update(now + timedelta(minutes=31), state, lambda: (_ for _ in ()).throw(OSError("x")))
    assert state["world"]["rows"]  # błąd nie kasuje poprzednich danych

    monkeypatch.setenv("RI_PLAN_FILE", str(tmp_path / "plan.json"))
    q = world.quotes(state)
    assert "180.00 EUR" in plan.command("/kup SAP.DE 180", q, now)
    assert "Nie śledzę" in plan.command("/kup ZZZZ 10", q, now)
    alerts = plan.check_levels(now, q, state)
    assert len(alerts) == 1 and "178.00 EUR" in alerts[0][1] and "250.00 EUR" in alerts[0][1]


def test_ipo_calendar_parsing():
    from datetime import datetime, timezone

    from market_reporter import calendar_events as ce

    doc = {"data": {"upcoming": {"upcomingTable": {"rows": [
        {"proposedTickerSymbol": "ABCD", "companyName": "Abcd Semiconductors", "proposedExchange": "NASDAQ Global",
         "proposedSharePrice": "18.00-20.00", "sharesOffered": "10,000,000", "expectedPriceDate": "12/17/2026",
         "dollarValueOfSharesOffered": "$200,000,000"},
        {"companyName": "Bez Daty Inc", "expectedPriceDate": ""}]}}}}
    ev = ce.parse_ipos(doc)
    assert len(ev) == 1 and ev[0]["type"] == "ipo" and ev[0]["date"].startswith("2026-12-17") and not ev[0]["confirmed"]
    assert "18.00-20.00" in ev[0]["note"] and "ABCD" in ev[0]["title"]
    assert ce.parse_ipos({}) == [] and ce.parse_ipos({"data": None}) == []
    months = []
    got = ce._ipos(datetime(2026, 12, 31, tzinfo=timezone.utc), get=lambda url: months.append(url[-7:]) or doc)
    assert months == ["2026-12", "2027-01"] and len(got) == 1  # bez duplikatów między miesiącami


def test_morning_intelligence_and_charlie_commands():
    from market_reporter import briefing, charlie

    assert set(briefing.SCHEMA["properties"]["dziewiec_pytan"]["required"]) == set(briefing.QUESTIONS) and len(briefing.QUESTIONS) == 9
    b = {"co_musze_wiedziec": ["a"], "zmiany_od_poprzedniego": "z", "wydarzenia_gospodarcze": "w",
         "obserwowane_spolki": [{"ticker": "ANT", "fakty": "f", "cena_czy_wartosc": "cena", "co_sie_zmienilo": "nic",
                                 "argumenty_za": ["rosną przychody"], "argumenty_przeciw": ["wysoka cena"],
                                 "czy_dane_wystarczaja": "częściowo", "brakujace_dane": "marże"}],
         "sektor_i_dolar": "s", "czynniki_wzrostowe": [], "czynniki_spadkowe": [], "najwieksze_ryzyka": [],
         "scenariusze": [], "brakujace_informacje": [],
         "dziewiec_pytan": {**{k: "odp" for k in briefing.QUESTIONS}, "ipo": ""}, "jutro": "CPI o 14:30",
         "glos": {"s15": "a", "s60": "b", "s180": "c"}}
    text = briefing.to_text("Raport poranny", "08:00", b, {})
    assert "Jakie zbliżają się IPO?\nBrak zweryfikowanych danych" in text and "przeciw: wysoka cena" in text
    assert "czy dane wystarczają do decyzji: częściowo" in text and "CPI o 14:30" in text
    old = {k: v for k, v in b.items() if k not in ("dziewiec_pytan", "jutro", "glos")}
    old["obserwowane_spolki"] = [{"ticker": "ANT", "fakty": "f", "cena_czy_wartosc": "cena"}]
    assert "ANT" in briefing.to_text("x", "y", old, {})  # starsze odprawy bez nowych pól dalej się wyświetlają

    assert charlie.parse_command("/dlaczego NVDA") == ("dlaczego", "NVDA")
    assert charlie.parse_command("/decyzja ANT") == ("decyzja", "ANT")
    state = {"world": {"rows": [
        {"ticker": "NVDA", "name": "Nvidia", "country": "USA", "sector": "Półprzewodniki", "currency": "USD", "price": 100.0,
         "change_pct": -5.0, "from_peak": -20.0},
        {"ticker": "AMD", "name": "AMD", "country": "USA", "sector": "Półprzewodniki", "currency": "USD", "price": 50.0, "change_pct": -1.0}]},
        "calendar": [{"ticker": "NVDA", "title": "Wyniki kwartalne: NVDA", "date": "2026-12-17T22:00:00+01:00"}]}
    f = charlie.focus("dlaczego nvda spada?", state)
    assert list(f) == ["NVDA"] and f["NVDA"]["srednia_zmiana_branzy_dzis_proc"] == -3.0 and f["NVDA"]["wydarzenia_w_kalendarzu"]


def test_local_api_bars_and_range_events():
    from market_reporter import api, charlie, world

    assert "^NDX" in world.tickers() and "^NDX" not in world.stock_tickers()
    calls = []

    def fetcher(t, i):
        calls.append((t, i))
        return [[1765375800, 1.0, 2.0, 0.5, 1.5, 100]]
    api._cache.clear()
    assert api.bars("NVDA", "2m", fetcher)[0] == 400 and api.bars("ZZZZ", "5m", fetcher)[0] == 404
    code, doc = api.bars("NVDA", "5m", fetcher, now=lambda: 1000.0)
    assert code == 200 and doc["candles"][0][4] == 1.5 and "opóźnione" in doc["source"]
    api.bars("NVDA", "5m", fetcher, now=lambda: 1030.0)      # z pamięci
    api.bars("NVDA", "5m", fetcher, now=lambda: 1100.0)      # po minucie pobiera ponownie
    assert len(calls) == 2
    assert api.bars("AMD", "1m", lambda t, i: (_ for _ in ()).throw(OSError("x")))[0] == 502

    state = {"companies": [{"ticker": "NVDA", "identity": {"filings": [
        {"date": "2026-11-20", "form": "10-Q", "opis": "raport kwartalny", "url": "u"}, {"date": "2026-01-01", "form": "8-K", "url": "x"}]}}],
        "alerts": [{"time": "2026-11-21T10:00:00+00:00", "text": "x", "signal": {"co_sie_wydarzylo": "kontrakt", "spolki": [{"ticker": "NVDA"}], "zrodla": ["z"]}},
                   {"time": "2026-11-22T10:00:00+00:00", "text": "inna spółka", "signal": {"spolki": [{"ticker": "AMD"}]}}],
        "calendar": [{"date": "2026-11-25T20:00:00+01:00", "title": "Decyzja Fed", "type": "fomc"}]}
    ev = charlie.range_events("NVDA", "2026-11-01", "2026-11-30", state)
    assert [e["rodzaj"] for e in ev] == ["dokument SEC", "alert agenta", "kalendarz"]


def test_quiet_hours_signal_categories_and_ai_limit(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from market_reporter import api, quiet, scanner

    assert len(scanner.CATEGORIES) == 17 and "kategoria" in scanner.SIGNAL_SCHEMA["required"]
    monkeypatch.delenv("QUIET_HOURS", raising=False)
    night, morning = datetime(2026, 12, 10, 1, 0, tzinfo=timezone.utc), datetime(2026, 12, 10, 7, 0, tzinfo=timezone.utc)  # 02:00 i 08:00 PL
    assert not quiet.is_quiet(night)
    monkeypatch.setenv("QUIET_HOURS", "23-7")
    assert quiet.is_quiet(night) and not quiet.is_quiet(morning)
    sent, clock = [], [night]
    deliver = quiet.wrap(lambda s, t: sent.append(s), tmp_path / "held.json", lambda: clock[0])
    deliver("Alert rynkowy", "a")
    deliver("Alert rynkowy", "a")                      # powtórka nie dubluje się
    deliver("Poziom kupna: ANT 110.00", "pilne")       # pilne przechodzi mimo ciszy
    assert sent == ["Poziom kupna: ANT 110.00"]
    clock[0] = morning
    deliver("Raport poranny", "r")
    assert sent[1].startswith("Z nocy: 1 ") and sent[2] == "Raport poranny"
    deliver("Kolejny", "k")
    assert len(sent) == 4                              # zestawienie wysłane tylko raz

    api._ai_calls.clear()
    assert all(api.ai_allowed(lambda: 100.0) for _ in range(api.AI_PER_HOUR)) and not api.ai_allowed(lambda: 200.0)
    assert api.ai_allowed(lambda: 100.0 + 3601)


def test_outbox_priority_dedup_retry_and_whatsapp_status(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from market_reporter import outbox, whatsapp

    for k in ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_ID", "WHATSAPP_TO", "WHATSAPP_API_VERSION", "APP_URL", "WHATSAPP_MIN_PRIORITY"):
        monkeypatch.delenv(k, raising=False)
    assert not whatsapp.enabled() and outbox.link(ticker="NVDA") is None
    monkeypatch.setenv("APP_URL", "https://example.test/app/")
    assert outbox.link(ticker="SAP.DE") == "https://example.test/app/wykres/?t=SAP.DE"
    assert outbox.link("alerty") == "https://example.test/app/alerty/"
    assert outbox.classify("Poziom kupna: ANT 110.00") == outbox.CRIT and outbox.classify("Raport poranny") == outbox.INFO

    monkeypatch.setenv("WHATSAPP_TOKEN", "tok")
    monkeypatch.setenv("WHATSAPP_PHONE_ID", "123")
    monkeypatch.setenv("WHATSAPP_TO", "+48 600 100 200")
    item = {"priority": outbox.WARN, "subject": "Cena NVDA: -5.2%", "text": "linia 1\n\nlinia 2\t  x", "link": "https://example.test/app/"}
    doc = whatsapp.payload(item)
    params = [p["text"] for p in doc["template"]["components"][0]["parameters"]]
    assert doc["to"] == "48600100200" and doc["type"] == "template" and len(params) == 3
    assert all("\n" not in p and "\t" not in p and "  " not in p for p in params) and params[1] == "linia 1 • linia 2 x"
    assert whatsapp.url() == "https://graph.facebook.com/123/messages"
    assert whatsapp.send(item, post=lambda u, d, t: {"messages": [{"id": "wamid.1"}]}) == "wamid.1"
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3")
    import hashlib
    import hmac
    body = b'{"entry":[{"changes":[{"value":{"statuses":[{"id":"wamid.1","status":"delivered"}]}}]}]}'
    assert whatsapp.signature_ok(body, "sha256=" + hmac.new(b"s3", body, hashlib.sha256).hexdigest())
    assert not whatsapp.signature_ok(body, "sha256=zle") and not whatsapp.signature_ok(body, None)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "v")
    assert whatsapp.verify({"hub.mode": "subscribe", "hub.verify_token": "v", "hub.challenge": "42"}) == "42"
    assert whatsapp.verify({"hub.mode": "subscribe", "hub.verify_token": "x"}) is None

    clock = [datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)]
    sent, fail = [], [True]

    def wa(it):
        if fail[0]:
            raise RuntimeError("API niedostępne")
        return "wamid.1"

    box = outbox.Outbox(tmp_path / "outbox.json", {"telegram": (lambda: True, lambda it: sent.append(it["subject"])),
                                                   "whatsapp": (lambda: True, wa)}, clock=lambda: clock[0])
    assert box.submit("Cena NVDA: -5.2%", "tekst") == "przyjęte" and box.submit("Cena NVDA: -5.2%", "tekst") == "powtórka"
    h = box.history()["items"][0]
    assert sent == ["Cena NVDA: -5.2%"] and h["priority"] == outbox.WARN
    assert h["channels"]["telegram"]["status"] == "wysłana" and h["channels"]["whatsapp"]["status"] == "ponawiam"
    box.flush()                                            # za wcześnie na ponowienie
    assert box.history()["items"][0]["channels"]["whatsapp"]["attempts"] == 1
    clock[0] += timedelta(minutes=2)
    fail[0] = False
    box.flush()
    ch = box.history()["items"][0]["channels"]["whatsapp"]
    assert ch["status"] == "przyjęta" and sent == ["Cena NVDA: -5.2%"]      # przyjęta, ale jeszcze nie dostarczona
    for s in whatsapp.statuses(__import__("json").loads(body)):
        assert box.apply_status(s["id"], s["status"], s["error"])
    assert box.history()["items"][0]["channels"]["whatsapp"]["status"] == "dostarczona"
    assert box.apply_status("wamid.1", "wysłana") and box.history()["items"][0]["channels"]["whatsapp"]["status"] == "dostarczona"
    assert "48600" not in str(box.history()) and "wamid" not in str(box.history())

    monkeypatch.setenv("ALERTS_PER_HOUR", "2")
    assert box.submit("Informacja 2", "b") == "przyjęte" and box.submit("Informacja 3", "c") == "limit"
    assert box.submit("Poziom kupna: ANT 110.00", "pilne") == "przyjęte"   # krytyczne omija limit częstotliwości
    monkeypatch.setenv("WHATSAPP_DAILY_LIMIT", "1")
    monkeypatch.setenv("ALERTS_PER_HOUR", "50")
    box.submit("Informacja 4", "d")
    assert box.history()["items"][0]["channels"]["whatsapp"]["status"].startswith("pominięta: dzienny limit")


def test_price_alert_ladder_rules_and_two_stage(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from market_reporter import price_alerts as pa

    monkeypatch.setenv("RI_PRICE_ALERTS_FILE", str(tmp_path / "pa.json"))
    monkeypatch.setenv("RI_PLAN_FILE", str(tmp_path / "plan.json"))
    monkeypatch.delenv("PRICE_ALERT_STEPS", raising=False)
    pa._samples.clear()
    now = datetime(2026, 12, 10, 16, 0, tzinfo=timezone.utc)
    q = lambda price, prev=100.0: {"NVDA": {"price": price, "prev_close": prev, "as_of": now.isoformat(), "source": "Alpaca (IEX)"}}  # noqa: E731
    assert pa.check(now, q(100.5), {}) == []
    a = pa.check(now, q(96.5), {}, ai=True)                # -3,5%: progi 1 i 3 naraz -> jeden alert o najwyższym
    assert len(a) == 1 and "próg 3%" in a[0]["text"] and a[0]["priority"] == "OSTRZEŻENIE"
    assert "Przyczyna: nieustalona" in a[0]["text"] and "Etap 1 z 2" in a[0]["text"]
    assert pa.check(now, q(96.4), {}) == []                # ten sam próg nie wraca
    assert pa.check(now, q(89.0), {})[0]["priority"] == "KRYTYCZNE"
    assert len(pa.check(now, q(101.2), {})) == 1           # wzrost to osobny kierunek
    assert pa.check(now, q(99.0, prev=100.0), {}) == [] and len(pa.check(now, q(98.0, prev=99.5), {})) == 1   # nowa sesja
    split = pa.check(now, q(49.0, prev=101.0), {}, ai=True)
    assert "splitu" in split[0]["text"] and split[0]["priority"] == "OSTRZEŻENIE"
    assert [p["ticker"] for p in pa.take_pending()] == ["NVDA"] and pa.take_pending() == []   # split nie idzie do analizy

    quotes = q(100.0)
    assert "Zapisane" in pa.command("/alert NVDA 2 5m", quotes, now)
    assert "Zapisane" in pa.command("/alert NVDA 10 zakup 120", quotes, now)
    assert "Zapisane" in pa.command("/alert NVDA cena 95", quotes, now)
    assert "Nie śledzę" in pa.command("/alert XXXX 5 1h", quotes, now) and pa.command("/alert NVDA 5 2h", quotes, now) == pa.HELP
    assert pa.command("cokolwiek", quotes, now) is None and "#1 NVDA: 2% od 5 minut" in pa.command("/alerty", quotes, now)
    fired = pa.check(now, quotes, {})                      # 100 wobec zakupu 120 = -16,7%
    assert [x["subject"] for x in fired] == ["Cena NVDA: -16.7% (zakup)"]
    later = now + timedelta(minutes=5)
    lq = {"NVDA": {**quotes["NVDA"], "price": 97.0, "as_of": later.isoformat()}}
    subjects = [x["subject"] for x in pa.check(later, lq, {})]
    assert "Cena NVDA: -3.5% (5m)" in subjects and not any("zakup" in s for s in subjects)   # zakup czeka na ponowne uzbrojenie
    assert pa.window_ref("NVDA", 900, later.timestamp()) is None                              # brak odczytu sprzed 15 min
    lq["NVDA"]["price"] = 94.0
    assert any(s == "Cena NVDA: poziom 95" for s in (x["subject"] for x in pa.check(later + timedelta(seconds=30), lq, {})))
    assert "Usunięto" in pa.command("/usunalert 1", quotes, now)

    charts = tmp_path / "charts"
    charts.mkdir()
    (charts / "NVDA.json").write_text('{"candles":[["2026-12-01",1,1,1,80,0],["2026-12-04",1,1,1,90,0],["2026-12-09",1,1,1,100,0]]}')
    assert pa.days_ref("NVDA", 7, now, charts) == 80 and pa.days_ref("NVDA", 3, now, charts) == 90
    assert pa.days_ref("NVDA", 30, now, charts) is None
    stale = {"price": 1, "as_of": (now - timedelta(hours=2)).isoformat()}
    assert not pa.fresh(stale, now) and pa.fresh({"as_of": "2026-12-10"}, now)
    ses = {"is_session": True, "open": "2026-12-10T14:30:00+00:00", "close": "2026-12-10T21:00:00+00:00"}
    assert pa.session_label("NVDA", now, ses) == "Sesja regularna w USA." and pa.session_label("SAP.DE", now, ses) == ""
    assert "Przed otwarciem" in pa.session_label("NVDA", now - timedelta(hours=3), ses)


def test_value_and_event_alerts_push_and_briefing_times(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from market_reporter import config, value_alerts, webpush
    from market_reporter.radar import valuation

    monkeypatch.setenv("RI_PLAN_FILE", str(tmp_path / "plan.json"))
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    f = {"revenue": 100e9, "fcf": 20e9, "shares": 1e9, "cash": 10e9, "debt": 5e9}
    state = {"companies": [{"ticker": "NVDA", "fundamentals": f}],
             "radar": {"models": {"NVDA": {"model": valuation.baseline_from_fundamentals(f), "od": "2026-11-01T00:00:00"}}}}
    assert value_alerts.check_value(now, state, {}) == []                      # te same dane - bez alertu
    state["companies"][0]["fundamentals"] = {**f, "revenue": 115e9}
    a = value_alerts.check_value(now, state, {"NVDA": {"price": 50.0}})        # cena nie wpływa na wynik
    assert len(a) == 1 and "Poprzednia wycena" in a[0]["text"] and "Przedział niepewności" in a[0]["text"]
    assert "przychody (USD): było 100.00 mld, jest 115.00 mld" in a[0]["text"] and a[0]["subject"].startswith("Wartość NVDA: +")
    assert value_alerts.check_value(now, state, {}) == []                      # po aktualizacji modelu nie powtarza

    ipo = {"date": "2026-12-15T15:30:00+01:00", "title": "Debiut giełdowy (IPO): Acme (ACME)", "type": "ipo", "confirmed": False, "note": "przedział ceny: 10-12 USD"}
    st = {"calendar": [ipo]}
    assert value_alerts.check_events(now, st) == []                            # pierwszy raz tylko zapamiętuje
    st["calendar"] = [ipo, {**ipo, "title": "Debiut giełdowy (IPO): Nowa (NOWA)"}]
    ev = value_alerts.check_events(now, st)
    assert len(ev) == 1 and ev[0]["subject"].startswith("Nowy debiut") and "niepotwierdzony" in ev[0]["text"]
    st["calendar"] = [{**ipo, "date": "2026-12-17T15:30:00+01:00"}, st["calendar"][1]]
    assert value_alerts.check_events(now, st)[0]["subject"].startswith("Zmiana terminu (było 2026-12-15)")

    monkeypatch.setenv("RI_PUSH_FILE", str(tmp_path / "push.json"))
    for k in ("VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"):
        monkeypatch.setenv(k, "x")
    assert not webpush.enabled() and not webpush.subscribe({"endpoint": "http://zle"})
    assert webpush.subscribe({"endpoint": "https://push.test/1", "keys": {"p256dh": "a", "auth": "b"}}) and webpush.enabled()
    got = []
    webpush.send({"priority": "KRYTYCZNE", "subject": "s", "text": "t", "link": None}, push=lambda sub, data: got.append(data))
    assert len(got) == 1 and "KRYTYCZNE: s" in got[0]
    pub, priv = webpush.generate()
    assert len(pub) == 87 and len(priv) == 43

    base = config.BRIEFING_SLOTS
    monkeypatch.setenv("BRIEFING_TIMES", "07:30,12:00,15:00,16:00,22:00")
    assert [t for t, _, _ in config._briefing_times(base)] == ["07:30", "12:00", "15:00", "16:00", "22:00"]
    monkeypatch.setenv("BRIEFING_TIMES", "7:30,25:00")
    assert config._briefing_times(base) == base


def _range_candles(n=400, lo=100.0, hi=120.0, period=20, start=None):
    """Kurs chodzący piłą między lo a hi; dzienny zakres 2%."""
    from datetime import date, timedelta
    d0 = start or date(2025, 1, 1)
    out = []
    for i in range(n):
        phase = (i % (2 * period)) / period
        c = lo + (hi - lo) * (phase if phase <= 1 else 2 - phase)
        out.append([(d0 + timedelta(days=i)).isoformat(), c, c * 1.01, c * 0.99, c, 1_000_000])
    return out


def test_volatility_engine(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timezone

    from market_reporter import api, volatility as vol

    monkeypatch.setenv("RI_PLAN_FILE", str(tmp_path / "plan.json"))
    cs = _range_candles()
    assert round(vol.amplitude(["d", 100, 110, 100, 105, 1]), 6) == 10.0          # (max - min) / min
    day = vol.sessions(cs, 5)[-1]
    assert day["amplitude"] == round((1.01 - 0.99) / 0.99 * 100, 2) and day["spread"] is None and day["turnover"] > 0
    s = vol.stats(cs, 20)
    assert s["sessions"] == 20 and s["amp_mean"] == s["amp_median"] == 2.02 and s["ret_std"] > 0 and s["max_drawdown"] <= 0
    assert vol.stats(cs[:15], 20) is None and vol.stats(cs, 1)["ret_std"] is None
    assert vol.max_drawdown([100, 120, 90, 130]) == -25.0
    b = vol.band(cs)
    assert 100 < b["low"] < b["high"] < 120 and b["returns"] >= 4 and b["breakouts"] == 0 and not b["left"]
    assert b["return_sessions_median"] and b["position"] in ("w zakresie", "poniżej zakresu", "powyżej zakresu")
    crash = cs + [[f"2027-01-{i + 1:02d}", 70, 71, 69, 70, 1_000_000] for i in range(12)]
    bc = vol.band(crash)
    assert bc["left"] and bc["breakouts"] == 1 and bc["position"] == "poniżej zakresu"
    liq = vol.liquidity(cs)
    assert liq["level"] == "wysoka" and liq["spread"] is None and liq["zero_volume_days20"] == 0
    assert vol.liquidity([[c[0], c[1], c[2], c[3], c[4], 100] for c in cs])["level"] == "niska"
    assert any("stary zakres" in f for f in vol.regime(crash, bc, vol.liquidity(crash)))
    bt = vol.backtest(cs)
    assert bt["trials"] >= 3 and bt["successes"] == bt["trials"] and 0 < bt["ret_median"] < 20 and bt["cost_pct"] == 0.5
    fall = [[c[0], c[1] * (1 - i / 500), c[2] * (1 - i / 500), c[3] * (1 - i / 500), c[4] * (1 - i / 500), c[5]] for i, c in enumerate(cs)]
    assert vol.backtest(fall)["successes"] < vol.backtest(fall)["trials"]         # nieudane próby są liczone
    assert vol.backtest(cs, cost_pct=2.0)["ret_median"] == round(bt["ret_median"] - 1.5, 2)

    charts = tmp_path / "data" / "charts"
    charts.mkdir(parents=True)
    rows = [{"ticker": "NVDA", "name": "Nvidia", "country": "USA", "region": "Ameryka Północna", "sector": "Półprzewodniki"},
            {"ticker": "TINY", "name": "Mała", "country": "USA", "region": "Ameryka Północna", "sector": "AI"},
            {"ticker": "^NDX", "name": "Nasdaq 100", "type": "index"}]
    (charts / "NVDA.json").write_text(json.dumps({"candles": cs}))
    (charts / "TINY.json").write_text(json.dumps({"candles": [[c[0], c[1], c[2], c[3], c[4], 10] for c in cs]}))
    now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    state = {"world": {"rows": rows}}
    out = tmp_path / "data" / "volatility.json"
    assert vol.update(now, state, charts, out) == []                               # pierwsza obserwacja nie alarmuje
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert [p["ticker"] for p in doc["profiles"]] == ["NVDA", "TINY"] and doc["unit"] == "sesje giełdowe"
    assert [r["ticker"] for r in doc["ranking"]] == ["NVDA"]                       # niska płynność nie trafia do rankingu
    r = doc["ranking"][0]
    assert r["range5"] and r["result_after_costs"]["trials"] >= 3 and "obsunięcie" in r["adverse"] and r["con"]
    assert len(doc["profiles"][0]["heat"]) == 30 and state["volatility_rank"][0]["ticker"] == "NVDA"
    assert vol.update(now, state, charts, out) == []                               # odświeżanie najwyżej co 6 h
    (charts / "NVDA.json").write_text(json.dumps({"candles": crash}))
    al = vol.update(now, state, charts, out, force=True)
    names = [a["subject"] for a in al]
    assert "Zmienność NVDA: opuszczenie zakresu" in names and "Zmienność NVDA: blisko minimum z roku" in names
    assert all("Niepewność" in a["text"] and "Źródło" in a["text"] for a in al)
    assert vol.update(now, state, charts, out, force=True) == []                   # ten sam warunek nie wraca

    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    bars = []
    for d in (8, 9):
        for hh, mm, hi_, v in ((8, 0, 100.5, 0), (9, 30, 103, 500), (9, 45, 101, 100), (12, 0, 100.5, 100), (15, 30, 101, 300), (17, 0, 100.2, 0)):
            bars.append([int(datetime(2026, 12, d, hh, mm, tzinfo=ny).timestamp()), 100, hi_, 100, 100, v])
    it = vol.intraday(bars)
    by = {x["bucket"]: x for x in it["buckets"]}
    assert it["days"] == 2 and by["Pierwsze 15 minut"]["amp_mean"] == 3.0 and by["Pierwsze 15 minut"]["volume_share"] == 50.0
    assert by["Ostatnia godzina"]["amp_mean"] == 1.0 and by["Po sesji (16:00-20:00)"]["volume_share"] == 0.0
    api._cache.clear()
    assert api.intraday("SAP.DE")[0] == 400 and api.intraday("XXXX")[0] == 404
    code, d = api.intraday("NVDA", fetcher=lambda t, i, pp: bars)
    assert code == 200 and d["days"] == 2


def test_decision_engine(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timedelta, timezone

    from market_reporter import decision as dec, volatility as vol

    monkeypatch.setenv("RI_PLAN_FILE", str(tmp_path / "plan.json"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert dec.wilson(8, 10) == (49.0, 94.3) and dec.wilson(0, 0) is None
    assert dec.correlation([1, 2, 3] * 12, [2, 4, 6] * 12) == 1.0 and dec.correlation([1, 2], [1, 2]) is None

    now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    row = {"ticker": "NVDA", "name": "Nvidia", "country": "USA", "region": "Ameryka Północna", "sector": "Półprzewodniki"}
    # długa historia piły 100-150, zakończona przy dolnej granicy zakresu (przy węższym zakresie strata przewyższa zysk)
    full = _range_candles(n=870, hi=150.0, start=datetime(2024, 1, 1).date())
    cs = full[:max(i for i, c in enumerate(full) if c[4] == 110.0) + 1]
    narrow = dec.assess(vol.profile(row, _range_candles(n=870, start=datetime(2024, 1, 1).date())[:842]), {}, now)
    assert narrow["trading"]["status"] == dec.AVOID and narrow["risk_reward"]["ratio"] < 1
    p = vol.profile(row, cs)
    assert p["backtest"]["trials"] >= dec.MIN_TRIALS and len(p["returns60"]) == 60
    a = dec.assess(p, {}, now)
    assert a["trading"]["status"] == dec.OK and a["entry_zone"]["low"] <= p["price"] <= a["entry_zone"]["high"]
    assert a["expected_value"]["kind"] == "z historii" and a["expected_value"]["edge"] and a["risk_reward"]["ratio"] >= dec.MIN_RR
    assert a["recovery"]["interval95"] and a["recovery"]["by_horizon"]["60"]["returned"] == a["recovery"]["successes"]
    assert a["investing"]["status"] == dec.NODATA and a["exit"]["invalidation"] < a["entry_zone"]["low"] < a["exit"]["target"]
    assert any("Minimum z przeszłości" in c for c in a["contra"]) and any("nie zamienia się sam" in r for r in a["exit"]["rules"])
    assert dec.assess(p, {}, now, suspended=True)["trading"]["status"] == dec.WATCH       # wstrzymany model nie daje okazji

    short = vol.profile(row, _range_candles(n=400)[:372])                                  # mało prób -> wrażliwość zamiast liczby
    s = dec.assess(short, {}, now)
    assert s["expected_value"]["kind"] == "wrażliwość" and len(s["expected_value"]["table"]) == 5 and s["trading"]["status"] != dec.OK
    assert s["expected_value"]["break_even_p"] and not s["recovery"]["enough"]
    thin = vol.profile(row, [[c[0], c[1], c[2], c[3], c[4], 10] for c in cs])
    assert dec.assess(thin, {}, now)["trading"]["status"] == dec.AVOID                     # niska płynność
    sg = {"spolki": [{"ticker": "NVDA"}], "wartosc_czy_nastroje": "wartość firmy", "co_sie_wydarzylo": "Utrata kluczowego klienta"}
    bad_news = {"alerts": [{"time": now.isoformat(), "signal": sg}]}
    assert dec.assess(p, bad_news, now)["trading"]["status"] == dec.WATCH                 # świeża informacja o wartości blokuje okazję
    falling = vol.profile(row, cs[:-1] + [[cs[-1][0], 106.0, 106.5, 104.5, 105.0, cs[-1][5]]])
    n = dec.assess(falling, bad_news, now)
    assert n["trading"]["status"] == dec.AVOID and "Utrata kluczowego klienta" in " ".join(n["contra"])
    assert dec.overreaction({"stats": {"5": {"change": -15.0}}}, -2.0, -1.0, [])["verdict"] == "możliwa"
    assert dec.overreaction({"stats": {"5": {"change": -15.0}}}, -2.0, -1.0, ["zła wiadomość"])["verdict"] == "nie"
    assert dec.overreaction({"stats": {"5": {"change": -15.0}}}, -13.0, None, [])["verdict"] == "nie"   # cała branża spadła

    # wycena: tryb inwestycyjny osobno od krótkoterminowego
    f = {"revenue": 100e9, "fcf": 30e9, "shares": 1e9, "cash": 0, "debt": 0}
    from market_reporter.radar import valuation
    st = {"companies": [{"ticker": "NVDA", "fundamentals": f, "identity": {"verified": True}}],
          "radar": {"models": {"NVDA": {"model": valuation.baseline_from_fundamentals(f)}}}}
    inv = dec.assess(p, st, now)["investing"]
    assert inv["status"] in (dec.OK, dec.WATCH, dec.NEUTRAL, dec.AVOID) and any("ROIC" in w for w in inv["why"])

    # pełny przebieg: plik decyzji, dziennik, alerty przy zmianie statusu, śledzenie wyniku
    charts = tmp_path / "data" / "charts"
    charts.mkdir(parents=True)
    mid = full[:max(i for i, c in enumerate(full[:len(cs) - 5]) if c[4] == 130.0) + 1]   # kurs w środku zakresu
    (charts / "NVDA.json").write_text(json.dumps({"candles": mid}))
    state = {"world": {"rows": [row]}}
    vpath, dpath = tmp_path / "data" / "volatility.json", tmp_path / "data" / "decisions.json"
    vol.update(now, state, charts, vpath)
    assert dec.update(now, state, vpath, dpath, {}) == []                                # pierwszy przebieg: bez alertów
    doc = json.loads(dpath.read_text(encoding="utf-8"))
    assert doc["items"][0]["trading"]["status"] != dec.OK and doc["performance"]["closed"] == 0 and len(doc["questions"]) == 7
    assert "zachowaj kapitał" in state["decision_summary"]["wniosek"].lower() and doc["journal"]["days"][0]["positive"] == 0
    assert dec.update(now, state, vpath, dpath, {}) == []                                # te same dane - nic nowego
    (charts / "NVDA.json").write_text(json.dumps({"candles": cs}))
    later = now + timedelta(hours=7)
    vol.update(later, state, charts, vpath)
    notes = dec.update(later, state, vpath, dpath, {})
    assert [x["subject"] for x in notes] == ["Decyzja NVDA: okazja warunkowa do sprawdzenia"]
    text = notes[0]["text"]
    assert all(w in text for w in ("Możliwy zysk", "Możliwa strata", "Warunki:", "Przeciw:", "Źródła:", "nie jest polecenie")) and "Krytyka AI niedostępna" in text
    j = dec.load_journal()
    sig = j["signals"][0]
    assert sig["model"] == dec.MODEL_VERSION and sig["expected_rate"] and not sig.get("outcome")
    hit = dec.update(later + timedelta(days=5), state, vpath, dpath, {"NVDA": {"price": sig["target"] + 1}})
    assert hit[0]["subject"] == "Decyzja NVDA: cel osiągnięty" and dec.load_journal()["signals"][0]["outcome"]["ret"] > 0
    assert dec.update(later + timedelta(days=6), state, vpath, dpath, {"NVDA": {"price": 1.0}}) == []   # zamknięty sygnał nie wraca

    lost = {"status": dec.OK, "ticker": "X", "expected_rate": 80.0, "outcome": {"kind": "teza podważona", "ret": -8.0}}
    losers = {"signals": [lost] * 10, "days": []}
    perf = dec.performance(losers)
    assert perf["suspended"] and perf["hit_rate"] == 0.0 and perf["expected_rate"] == 80.0
    assert not dec.performance({"signals": losers["signals"][:9], "days": []})["suspended"]
