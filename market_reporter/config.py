"""Konfiguracja: zapytania newsowe, tickery, serie stóp procentowych."""
import json
from pathlib import Path
from zoneinfo import ZoneInfo

NY_TZ = ZoneInfo("America/New_York")
PL_TZ = ZoneInfo("Europe/Warsaw")

WATCHLIST = json.loads((Path(__file__).parent / "watchlist.json").read_text(encoding="utf-8"))["companies"]

# Zapytania do Google News RSS (sekcja -> lista zapytań)
NEWS_QUERIES = {
    "Anthropic": [
        "Anthropic",
        "Anthropic Claude",
        "Anthropic stock ANT Nasdaq",
        "Anthropic lock-up OR Nasdaq-100 OR analyst rating",
    ],
    "Rynek USA": [
        "stock market today Wall Street",
        "S&P 500 Nasdaq Dow Jones",
        "earnings report beats OR misses",
    ],
    "Makro i Fed": [
        "Federal Reserve interest rates Powell",
        "CPI inflation report",
        "jobs report nonfarm payrolls",
        "Treasury yields bond market",
    ],
    "AI i Big Tech": [
        "OpenAI OR Nvidia OR Microsoft OR Google AI",
        "AMD OR Broadcom OR TSMC OR ASML AI chips",
        "Meta OR Oracle OR xAI AI data center",
        "AI model launch benchmark OR pricing API",
    ],
    "Kontrakty i inwestycje w technologie": [
        "AI contract awarded OR signs agreement cloud",
        "data center investment gigawatt OR billion AI",
        "government AI contract OR procurement semiconductors",
    ],
    "Polityka i technologia": [
        "AI chips export controls China",
        "CHIPS Act OR semiconductor subsidies",
        "EU AI Act OR AI regulation",
        "Taiwan semiconductor geopolitics",
    ],
    "Debiuty technologiczne (IPO)": [
        "tech IPO files S-1 OR F-1",
        "technology IPO pricing OR roadshow OR price range",
        "IPO postponed OR withdrawn technology company",
        "AI startup funding round valuation",
        "semiconductor OR cybersecurity IPO",
    ],
}

# Dodatkowe kanały RSS (bez klucza API)
EXTRA_FEEDS = {
    "Rynek USA": [
        "https://feeds.content.dowjones.io/public/rss/mw_topstories",
        "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    ],
    "Makro i Fed": [
        "https://www.federalreserve.gov/feeds/press_all.xml",
    ],
}

# Notowania (Yahoo Finance przez yfinance, dane opóźnione). Anthropic: Nasdaq, ticker ANT
# (tożsamość weryfikowana dodatkowo w SEC EDGAR - patrz sec.py).
TICKERS = {
    "Indeksy": {
        "^GSPC": "S&P 500",
        "^IXIC": "Nasdaq Composite",
        "^DJI": "Dow Jones",
        "^RUT": "Russell 2000",
        "^VIX": "VIX (zmienność)",
        "ES=F": "Kontrakty S&P 500",
        "NQ=F": "Kontrakty Nasdaq 100",
    },
    "Anthropic i ekosystem": {
        "ANT": "Anthropic",
        "AMZN": "Amazon (inwestor, AWS)",
        "GOOGL": "Alphabet (inwestor, Google Cloud)",
        "NVDA": "Nvidia (chipy AI)",
        "MSFT": "Microsoft",
        "CRM": "Salesforce (inwestor)",
    },
    "Łańcuch technologii AI": {
        "ASML": "ASML (maszyny do produkcji chipów)",
        "TSM": "TSMC (produkcja chipów)",
        "AMD": "AMD (układy obliczeniowe)",
        "AVGO": "Broadcom (układy i sieci)",
        "META": "Meta (modele AI)",
        "ORCL": "Oracle (chmura)",
    },
    "Stopy i obligacje": {
        "^IRX": "US 13-tyg. T-Bill (%)",
        "^FVX": "US 5Y (%)",
        "^TNX": "US 10Y (%)",
        "^TYX": "US 30Y (%)",
    },
    "Waluty, surowce, krypto": {
        "DX-Y.NYB": "Indeks dolara (DXY)",
        "EURUSD=X": "EUR/USD",
        "USDPLN=X": "USD/PLN",
        "EURPLN=X": "EUR/PLN",
        "GC=F": "Złoto",
        "CL=F": "Ropa WTI",
        "BTC-USD": "Bitcoin",
    },
}

# Serie FRED (CSV bez klucza): oficjalne stopy
FRED_SERIES = {
    "DFF": "Efektywna stopa Fed Funds (%)",
    "DFEDTARU": "Górna granica celu Fed (%)",
    "DGS2": "US 2Y (%)",
    "DGS10": "US 10Y (%)",
    "T10Y2Y": "Spread 10Y-2Y (pp)",
    "MORTGAGE30US": "Kredyt hipoteczny 30Y (%)",
    "CPIAUCSL": "CPI - indeks cen konsumpcyjnych",
    "PPIFIS": "PPI - ceny producentów",
    "UNRATE": "Stopa bezrobocia (%)",
    "PAYEMS": "Zatrudnienie poza rolnictwem (tys.)",
    "GDPC1": "Realny PKB (mld USD)",
    "M2SL": "Podaż pieniądza M2 (mld USD)",
    "WALCL": "Bilans Fed (mln USD)",
}

MAX_NEWS_PER_SECTION = 15
NEWS_LOOKBACK_HOURS = 24
CLAUDE_MODEL = "claude-opus-5-5"

# Godziny odpraw (czas polski) - wg specyfikacji
BRIEFING_SLOTS = [
    ("08:00", "morning", "Raport poranny"),
    ("13:00", "presession", "Analiza przedsesyjna"),
    ("15:15", "prep", "Przygotowanie do sesji"),
    ("16:00", "verify", "Weryfikacja scenariuszy"),
    ("22:15", "summary", "Podsumowanie dnia"),
]


def _briefing_times(slots: list) -> list:
    """BRIEFING_TIMES=08:00,13:00,15:15,16:00,22:15 w .env zmienia godziny odpraw (czas polski, w tej kolejności)."""
    import os
    import re
    raw = [x.strip() for x in os.environ.get("BRIEFING_TIMES", "").split(",") if x.strip()]
    if len(raw) != len(slots) or not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x) for x in raw):
        return slots
    return [(t, k, title) for t, (_, k, title) in zip(raw, slots)]


BRIEFING_SLOTS = _briefing_times(BRIEFING_SLOTS)
