"""Konfiguracja: zapytania newsowe, tickery, serie stóp procentowych."""
from zoneinfo import ZoneInfo

NY_TZ = ZoneInfo("America/New_York")

# Zapytania do Google News RSS (sekcja -> lista zapytań)
NEWS_QUERIES = {
    "Anthropic": [
        "Anthropic",
        "Anthropic Claude",
        "Anthropic funding OR valuation OR IPO",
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
        "AI chips export regulation",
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

# Notowania (Yahoo Finance przez yfinance). Anthropic nie jest spółką
# publiczną, więc śledzimy główne powiązane spółki (inwestorzy/partnerzy).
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
    "Powiązane z Anthropic": {
        "AMZN": "Amazon (inwestor, AWS)",
        "GOOGL": "Alphabet (inwestor, Google Cloud)",
        "NVDA": "Nvidia (chipy AI)",
        "MSFT": "Microsoft",
        "CRM": "Salesforce (inwestor)",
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
}

MAX_NEWS_PER_SECTION = 15
NEWS_LOOKBACK_HOURS = 24
CLAUDE_MODEL = "claude-opus-5-5"
