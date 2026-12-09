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
    "NVDA": {"group": "Powiązane z Anthropic", "name": "Nvidia", "price": 200.0, "prev_close": 210.0, "change_pct": -4.76},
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
    sig = {"kierunek": "wzrost", "pewnosc": 70, "istotny": True, "horyzont": "dziś",
           "instrumenty": [{"nazwa": "Amazon", "kierunek": "wzrost", "dlaczego": "inwestor"}],
           "kluczowe_newsy": ["Anthropic raises new funding"], "uzasadnienie": "Nowe finansowanie.",
           "ryzyka": "Już wycenione."}
    monkeypatch.setattr(scanner, "ai_signal", lambda *a: sig)
    alert, _ = scanner.run_scan(NOW, items, QUOTES, state)
    assert "WZROST" in alert and "pewność 70%" in alert
    monkeypatch.setattr(scanner, "ai_signal", lambda *a: {**sig, "pewnosc": 40})
    alert, _ = scanner.run_scan(NOW, items, QUOTES, state)
    assert alert is None
