from datetime import datetime, timedelta, timezone

import pandas as pd

from market_reporter.radar import analyze, collect, credibility, events, reaction, sec_ext, valuation
from market_reporter.radar import run as radar

NOW = datetime(2026, 12, 9, 15, 30, tzinfo=timezone.utc)


def item(**kw):
    base = dict(source="SEC 8-K", source_type="komunikat spółki", official=True, url="https://sec.gov/x",
                title="Nvidia reports record revenue", published=NOW.isoformat(),
                text="Jensen Huang said: “Demand for Blackwell is incredible,” adding that revenue grew 60% year over year. " * 8)
    base.update(kw)
    return collect.Item(**base)


def analysis(**kw):
    a = {"istotna": True, "pewnosc": 70, "kto": "Jensen Huang", "stanowisko": "CEO", "kiedy_i_gdzie": "8-K",
         "co_powiedzial": "x", "cytaty": [{"oryginal": "Demand for Blackwell is incredible", "tlumaczenie": "Popyt..."},
                                          {"oryginal": "We will triple revenue next year", "tlumaczenie": "zmyślone"}],
         "kontekst": "", "nowa_informacja": "Przychody +60% r/r", "zmiana_deklaracji": {"czy": "nie", "wyjasnienie": ""},
         "dane_czy_obietnice": "konkretne dane finansowe",
         "warstwy": {"fakty": [], "deklaracje_zarzadu": [], "opinie": [], "interpretacja_ai": []},
         "wplyw_cena_krotko": {"kierunek": "wzrost", "uzasadnienie": ""},
         "wplyw_wartosc_dlugo": {"kierunek": "pozytywny", "uzasadnienie": "Wyższe przepływy."},
         "wartosc_czy_nastroje": "oba", "argumenty_przeciwne": "", "do_potwierdzenia": [], "spolki": ["NVDA"],
         "deklaracje_do_rejestru": [{"typ": "przychody", "tresc": "wzrost", "cytat": "revenue grew 60% year over year",
                                     "wartosc_liczbowa": "0.6", "termin_weryfikacji": "2026-12-01", "ticker": "NVDA"}],
         "propozycja_wyceny": {"czy": True, "ticker": "NVDA", "zmiany": [{"parametr": "g1", "nowa_wartosc": "0.3", "uzasadnienie": "x"}],
                               "niepewnosc": "średnia"},
         "zapowiedziane_wydarzenia": []}
    a.update(kw)
    return a


def test_quote_verification_drops_invented_quotes():
    a = analyze.enforce_rules(analysis(), item())
    assert [c["oryginal"] for c in a["cytaty"]] == ["Demand for Blackwell is incredible"]  # typograficzne cudzysłowy OK
    assert a["cytaty_odrzucone"] == 1
    assert a["deklaracje_do_rejestru"][0]["cytat"]  # dosłowny - zachowany


def test_no_valuation_change_from_sentiment_only():
    a = analyze.enforce_rules(analysis(wartosc_czy_nastroje="nastroje rynku"), item())
    assert a["propozycja_wyceny"]["czy"] is False and "tonu" in a["propozycja_wyceny"]["odrzucono"]
    a = analyze.enforce_rules(analysis(dane_czy_obietnice="obietnice/deklaracje"), item())
    assert a["propozycja_wyceny"]["czy"] is False


def test_dedupe_same_story_other_source():
    a = item(url="https://a", title="Jensen Huang says AI demand remains strong in interview", official=False)
    b = item(url="https://b", title="AI demand remains strong, Jensen Huang says in interview", official=False)
    c = item(url="https://c", title="Fed holds rates steady", official=False)
    fresh, dups = collect.dedupe([a, b, c], {}, [])
    assert len(fresh) == 2 and len(dups) == 1


def test_tagging_and_relevance():
    pidx = collect.people_index([{"name": "Dario Amodei", "aliases": ["Amodei"], "companies": ["ANT"]}])
    it = collect.tag(item(official=False, text="", title="Amodei says Claude revenue doubled"), pidx, collect.company_index())
    assert it.people == ["Dario Amodei"] and "ANT" in it.companies and collect.relevant(it)
    it2 = collect.tag(item(official=False, text="", title="Amodei photo gallery"), pidx, collect.company_index())
    assert not collect.relevant(it2)


FORM4 = """<?xml version="1.0"?><ownershipDocument><aff10b5One>1</aff10b5One>
<reportingOwner><reportingOwnerId><rptOwnerName>Huang Jen Hsun</rptOwnerName></reportingOwnerId>
<reportingOwnerRelationship><isDirector>1</isDirector><isOfficer>1</isOfficer><officerTitle>President and CEO</officerTitle></reportingOwnerRelationship></reportingOwner>
<nonDerivativeTable><nonDerivativeTransaction><transactionDate><value>2026-11-20</value></transactionDate>
<transactionCoding><transactionCode>S</transactionCode></transactionCoding>
<transactionAmounts><transactionShares><value>1000</value></transactionShares><transactionPricePerShare><value>150.5</value></transactionPricePerShare>
<transactionAcquiredDisposedCode><value>D</value></transactionAcquiredDisposedCode></transactionAmounts>
<postTransactionAmounts><sharesOwnedFollowingTransaction><value>5000</value></sharesOwnedFollowingTransaction></postTransactionAmounts>
</nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>"""


def test_form4_parse_and_insiders():
    f = sec_ext.parse_form4(FORM4)
    assert f["plan_10b5_1"] and f["transactions"][0]["code"] == "S" and f["transactions"][0]["price"] == 150.5
    ins = sec_ext.insiders_from_trades([{"filed": "2026-11-21", **f}], "NVDA")
    assert ins[0]["role"] == "President and CEO" and ins[0]["zrodlo"] == "SEC Form 4"


def test_sell_after_optimism_flag_ignores_10b5_1_plan():
    f = sec_ext.parse_form4(FORM4)
    st = [{"published": "2026-11-10T12:00:00+00:00", "people": [], "analiza": analysis()}]
    with_plan = credibility.person_summary("Jensen Huang", [], st, [{"url": "u", **f}])
    assert not any("poza planem" in x for x in with_plan["sygnaly"])
    f["plan_10b5_1"] = False
    no_plan = credibility.person_summary("Jensen Huang", [], st, [{"url": "u", **f}])
    assert any("poza planem" in x for x in no_plan["sygnaly"])


def test_reaction_windows_from_minute_bars():
    idx = pd.date_range("2026-12-09 14:30", periods=120, freq="1min", tz="UTC")
    bars = pd.DataFrame({"Close": [100 + i * 0.1 for i in range(120)], "Volume": [10] * 120}, index=idx)
    r = reaction.window_returns(bars, datetime(2026, 12, 9, 14, 40, tzinfo=timezone.utc))
    assert r["przed"] == 101.0
    assert round(r["5 min"]["zmiana_proc"], 3) == round((101.5 / 101 - 1) * 100, 3)
    assert "1 h" in r and round(r["1 h"]["zmiana_proc"], 2) == round((107.0 / 101 - 1) * 100, 2)


def test_valuation_proposal_and_python_ts_parity():
    m = {"revenue": 30e9, "marginNow": -0.0333, "shares": 15e9, "cash": 90e9, "debt": 0, "r": 0.10, "tg": 0.03,
         "g1": 0.20, "g2": 0.10, "marginT": 0.25}
    assert abs(valuation.per_share(m) - 21.09) < 0.05  # ta sama wartość co w aplikacji web (21,09 USD)
    p = valuation.propose(m, [{"parametr": "g1", "nowa_wartosc": "0.3", "uzasadnienie": "x"}], 100, "r", "wysoka")
    assert p["nowa_wycena"] > p["poprzednia_wycena"] and p["status"].startswith("propozycja")


def test_reminders_and_post_event():
    ev = [{"id": "e1", "title": "Wyniki NVDA", "date": (NOW + timedelta(minutes=40)).isoformat(), "remind_minutes": 60,
           "analyze_after": True}]
    assert events.reminders_due(ev, [], NOW) and not events.reminders_due(ev, ["e1"], NOW)
    assert not events.post_due(ev, [], NOW)
    assert events.post_due(ev, [], NOW + timedelta(hours=3))


def test_radar_cycle_end_to_end(monkeypatch, tmp_path):
    sent = []
    monkeypatch.setattr(radar, "refresh_company_data", lambda *a: None)
    monkeypatch.setattr(radar.collect, "from_news", lambda *a: ([], "OK (0)"))
    monkeypatch.setattr(radar.collect, "from_official_rss", lambda *a: [item()])
    monkeypatch.setattr(radar.collect, "from_youtube", lambda *a: [])
    monkeypatch.setattr(radar.collect, "enrich_pages", lambda *a, **k: None)
    monkeypatch.setattr(radar.llm, "available", lambda: True)
    monkeypatch.setattr(radar.analyze, "analyze", lambda it, ctx: analyze.enforce_rules(analysis(), it))
    monkeypatch.setattr(radar.reaction, "snapshot_spread", lambda t: {})
    monkeypatch.setattr(radar.reaction, "measure", lambda *a: {"kompletne": False})
    monkeypatch.setattr(radar.credibility, "evaluate", lambda *a: [])
    rs = {"models": {"NVDA": {"model": {"revenue": 1e11, "marginNow": 0.4, "shares": 2.4e10, "cash": 0, "debt": 0,
                                        "r": 0.1, "tg": 0.03, "g1": 0.2, "g2": 0.1, "marginT": 0.4}}}}
    quotes = {"NVDA": {"price": 150.0}}
    rs = radar.run(NOW, rs, lambda s, t: sent.append(t), [], [], quotes, [])
    assert len(rs["statements"]) == 1 and rs["statements"][0]["wycena"]["ticker"] == "NVDA"
    assert len(sent) == 1 and "Co się wydarzyło?" in sent[0] and "Demand for Blackwell" in sent[0]
    assert rs["claims"][0]["status"] == "oczekuje"
    rs = radar.run(NOW + timedelta(minutes=15), rs, lambda s, t: sent.append(t), [], [], quotes, [])
    assert len(rs["statements"]) == 1 and len(sent) == 1  # bez powtórek
    radar.export(rs, tmp_path / "radar.json", NOW)
    assert (tmp_path / "radar.json").stat().st_size > 100
