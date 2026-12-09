"""Kalendarz: posiedzenia FOMC (federalreserve.gov), publikacje BLS (ICS), wyniki spółek (yfinance)."""
from __future__ import annotations

import logging
import re
import urllib.request
from datetime import datetime, timedelta

from . import config

log = logging.getLogger(__name__)
UA = {"User-Agent": "Mozilla/5.0 (RationalInvestor calendar)"}
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september",
     "october", "november", "december"], 1)}

# Wyjaśnienia typów wydarzeń (edukacyjne, nie dane rynkowe)
EXPLAINERS = {
    "fomc": {
        "co": "Posiedzenie Komitetu Otwartego Rynku Fed: decyzja o stopach procentowych w USA (komunikat zwykle 20:00 czasu PL, konferencja prezesa 20:30).",
        "dlaczego": "Stopa Fed to 'cena pieniądza'. Od niej zależy oprocentowanie kredytów, obligacji i to, jak inwestorzy wyceniają przyszłe zyski spółek.",
        "mechanizm": "Wyższe stopy = przyszłe zyski są mniej warte dziś (wyższe dyskonto) - szczególnie bolesne dla spółek wzrostowych, np. technologicznych. Niższe stopy działają odwrotnie.",
        "wzrost": "Obniżka lub sygnał przyszłych obniżek większy niż oczekiwał rynek.",
        "spadek": "Brak oczekiwanej obniżki, 'jastrzębi' ton prezesa, wyższe prognozy stóp (dot plot).",
        "w_cenie": "Rynek zwykle z wyprzedzeniem wycenia decyzję (kontrakty na stopy, narzędzie FedWatch). Liczy się NIESPODZIANKA, nie sama decyzja.",
        "obserwuj": "Treść komunikatu, prognozy członków Fed (dot plot), konferencja prezesa, reakcja rentowności 2Y i 10Y oraz dolara.",
    },
    "cpi": {
        "co": "Publikacja inflacji konsumenckiej CPI (Bureau of Labor Statistics), zwykle 14:30 czasu PL.",
        "dlaczego": "Inflacja decyduje o tym, czy Fed może obniżać stopy.",
        "mechanizm": "Wyższa inflacja od oczekiwań -> mniejsza szansa na obniżki -> wyższe rentowności -> presja na wyceny spółek wzrostowych.",
        "wzrost": "Inflacja niższa od prognoz.",
        "spadek": "Inflacja wyższa od prognoz, zwłaszcza inflacja bazowa (bez żywności i energii).",
        "w_cenie": "Rynek zna konsensus prognoz - reaguje na różnicę między odczytem a prognozą.",
        "obserwuj": "CPI bazowa m/m i r/r, usługi, mieszkania; reakcja kontraktów i rentowności.",
    },
    "ppi": {
        "co": "Inflacja cen producentów PPI (BLS).", "dlaczego": "Wczesny sygnał presji kosztowej, która może przejść na ceny konsumenckie i marże.",
        "mechanizm": "Rosnące koszty producentów -> niższe marże albo wyższe ceny dla klientów.",
        "wzrost": "PPI niższe od prognoz.", "spadek": "PPI wyższe od prognoz.",
        "w_cenie": "Zwykle mniejszy wpływ niż CPI.", "obserwuj": "PPI bazowe, usługi.",
    },
    "jobs": {
        "co": "Raport z rynku pracy (Employment Situation: zatrudnienie NFP, stopa bezrobocia, płace), zwykle pierwszy piątek miesiąca 14:30 czasu PL.",
        "dlaczego": "Silny rynek pracy = silna gospodarka, ale też ryzyko inflacji płacowej i wyższych stóp.",
        "mechanizm": "Za silne dane mogą paradoksalnie szkodzić akcjom (Fed nie obniży stóp); za słabe - budzą obawy o recesję.",
        "wzrost": "Dane 'umiarkowane' - gospodarka rośnie bez przegrzania.", "spadek": "Skrajne odczyty w którąkolwiek stronę.",
        "w_cenie": "Reakcja zależy od różnicy wobec konsensusu i rewizji poprzednich miesięcy.",
        "obserwuj": "Zatrudnienie, rewizje, płace godzinowe, stopa bezrobocia.",
    },
    "gdp": {
        "co": "Publikacja PKB (Bureau of Economic Analysis).", "dlaczego": "Miara tempa całej gospodarki.",
        "mechanizm": "Szybszy wzrost = wyższe przychody firm, ale też ryzyko inflacji.",
        "wzrost": "PKB powyżej prognoz przy spokojnej inflacji.", "spadek": "Wyraźne spowolnienie lub stagflacja.",
        "w_cenie": "Dane kwartalne - dużo już wiadomo z danych miesięcznych.", "obserwuj": "Konsumpcja, inwestycje, deflator PKB.",
    },
    "earnings": {
        "co": "Publikacja wyników kwartalnych spółki (data z Yahoo Finance - potwierdź na stronie Investor Relations).",
        "dlaczego": "Wyniki to twarde dane o przychodach, marżach i przepływach - podstawa wyceny.",
        "mechanizm": "Kurs reaguje na różnicę wobec oczekiwań oraz na prognozy (guidance) na kolejne kwartały.",
        "wzrost": "Wyniki i prognozy powyżej oczekiwań, rosnące marże i FCF.",
        "spadek": "Słabsze prognozy, spadające marże, rosnące koszty (np. infrastruktury AI).",
        "w_cenie": "Przy wysokich oczekiwaniach nawet dobre wyniki mogą spowodować spadek.",
        "obserwuj": "Przychody, marża brutto, FCF, prognozy, komentarze zarządu na konferencji.",
    },
}

BLS_KEYWORDS = {
    "consumer price index": "cpi", "producer price index": "ppi", "employment situation": "jobs",
    "job openings": "jobs",
}


def _fomc(now: datetime) -> list[dict]:
    url = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
    req = urllib.request.Request(url, headers=UA)
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    events = []
    for block in re.split(r'<div class="panel panel-default">', html)[1:]:
        ym = re.search(r"(\d{4}) FOMC Meetings", block)
        if not ym:
            continue
        year = int(ym.group(1))
        for m, d in re.findall(
                r'fomc-meeting__month[^>]*>\s*<strong>([A-Za-z/]+)</strong>.*?fomc-meeting__date[^>]*>([\d\-*]+)',
                block, re.S):
            month = MONTHS.get(m.split("/")[-1].lower())
            days = re.findall(r"\d+", d)
            if not month or not days:
                continue
            try:
                ny = datetime(year, month, int(days[-1]), 14, 0, tzinfo=config.NY_TZ)
            except ValueError:
                continue
            events.append({"date": ny.astimezone(config.PL_TZ).isoformat(),
                           "title": "Decyzja Fed (FOMC) w sprawie stóp procentowych", "type": "fomc",
                           "source": "Federal Reserve", "url": url, "confirmed": True,
                           "note": "Godzina orientacyjna (14:00 czasu NY)." + (" Posiedzenie z projekcjami (*)." if "*" in d else "")})
    return events


def _ics_events(url: str, now: datetime) -> list[dict]:
    req = urllib.request.Request(url, headers=UA)
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore").replace("\r\n ", "")
    events = []
    for ev in text.split("BEGIN:VEVENT")[1:]:
        summ = re.search(r"SUMMARY[^:]*:(.+)", ev)
        start = re.search(r"DTSTART[^:]*:(\d{8})(?:T(\d{4}))?", ev)
        if not (summ and start):
            continue
        title = summ.group(1).strip()
        etype = next((t for k, t in BLS_KEYWORDS.items() if k in title.lower()), None)
        if not etype:
            continue
        d = datetime.strptime(start.group(1), "%Y%m%d").date()
        hhmm = start.group(2) or "0830"
        ny = datetime(d.year, d.month, d.day, int(hhmm[:2]), int(hhmm[2:]), tzinfo=config.NY_TZ)
        events.append({"date": ny.astimezone(config.PL_TZ).isoformat(), "title": title, "type": etype,
                       "source": "Bureau of Labor Statistics", "url": "https://www.bls.gov/schedule/",
                       "confirmed": True})
    return events


def _earnings(tickers: list[str]) -> list[dict]:
    import yfinance as yf

    out = []
    for t in tickers:
        try:
            cal = yf.Ticker(t).calendar or {}
            dates = cal.get("Earnings Date") or []
            for d in dates[:1]:
                out.append({"date": f"{d.isoformat()}T22:00:00+01:00", "title": f"Wyniki kwartalne: {t}",
                            "type": "earnings", "source": "Yahoo Finance (potwierdź w Investor Relations)",
                            "url": f"https://finance.yahoo.com/quote/{t}", "confirmed": False,
                            "note": "Dokładna godzina niepotwierdzona (zwykle przed otwarciem lub po zamknięciu)."})
        except Exception as exc:
            log.warning("Kalendarz wyników %s: %s", t, exc)
    return out


def fetch_calendar(now: datetime, tickers: list[str]) -> tuple[list[dict], dict]:
    events, status = [], {}
    for name, fn in (("Federal Reserve (FOMC)", lambda: _fomc(now)),
                     ("BLS (CPI, PPI, rynek pracy)", lambda: _ics_events("https://www.bls.gov/schedule/news_release/bls.ics", now)),
                     ("Wyniki spółek (Yahoo)", lambda: _earnings(tickers))):
        try:
            got = fn()
            events += got
            status[name] = f"OK ({len(got)})"
        except Exception as exc:
            status[name] = f"Błąd: {exc}"
            log.warning("Kalendarz %s: %s", name, exc)
    lo, hi = (now - timedelta(days=1)).isoformat()[:10], (now + timedelta(days=366)).isoformat()[:10]
    events = sorted((e for e in events if lo <= e["date"][:10] <= hi), key=lambda e: e["date"])
    return events, status
