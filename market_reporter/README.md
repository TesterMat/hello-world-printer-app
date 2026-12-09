# Market Reporter — Anthropic + rynek USA + stopy procentowe

Automatyczne raporty do podejmowania decyzji na podstawie faktów i liczb:

| Raport | Kiedy (czas Nowy Jork / Polska*) | Zawartość |
|---|---|---|
| Przed otwarciem | 8:35 NY / 14:35 PL | newsy z 24h, kontrakty na indeksy, kursy, stopy, analiza dnia |
| Co godzinę w trakcie sesji | 9:35–15:35 NY / 15:35–21:35 PL | **tylko zmiany** od poprzedniego raportu: ruchy cen, nowe nagłówki |
| Po zamknięciu | 16:35 NY / 22:35 PL | podsumowanie dnia, ruch od pierwszego raportu, co dalej |

\* W okresach, gdy zmiana czasu w USA i w Europie nie pokrywa się, różnica może wynosić 5 h.

## Skaner co 15 minut (agent alertów)
Workflow `.github/workflows/market-scan.yml` co 15 min (dni robocze, 7:00–17:59 NY = ok. 13:00–23:59 PL):
1. pobiera nagłówki i notowania, wybiera tylko **nowe** od poprzedniego skanu,
2. Claude ocenia: **wzrost / spadek / neutralnie / niepewnie**, pewność 0–100, które instrumenty, dlaczego, ryzyka,
3. **alert wysyła tylko gdy coś jest istotne** (pewność ≥ `ALERT_MIN_CONFIDENCE`, domyślnie 60)
   albo gdy cena ruszyła ponad próg w ~15 min (np. S&P 500 ±0,5%, Nvidia ±2%, VIX ±8%) — progi w `scanner.py`.

Próg pewności zmienisz w Settings → Secrets and variables → Actions → **Variables**: `ALERT_MIN_CONFIDENCE`.
Lokalnie: `python -m market_reporter --mode scan --force --dry-run`.

Sygnał jest oceną prawdopodobieństwa na podstawie newsów, a nie pewną prognozą.

## Co zbiera
- **Newsy**: Google News RSS (Anthropic, Claude, finansowanie/wycena/IPO; rynek USA; Fed, CPI, rynek pracy,
  rentowności; AI i Big Tech) + MarketWatch, CNBC, komunikaty Fed. Deduplikacja, tylko ostatnie 24 h.
- **Notowania** (Yahoo Finance): S&P 500, Nasdaq, Dow, Russell, VIX, kontrakty ES/NQ; spółki powiązane z
  Anthropic (Amazon, Alphabet, Nvidia, Microsoft, Salesforce); rentowności 13W/5Y/10Y/30Y; DXY, EUR/USD,
  USD/PLN, złoto, ropa, bitcoin.
- **Stopy** (FRED): Fed Funds (efektywna i cel), 2Y, 10Y, spread 10Y-2Y, hipoteka 30Y.
- **Analiza** (Claude, opcjonalnie): fakty vs. interpretacja, wpływ na powiązane spółki, na co uważać.

Anthropic nie jest spółką giełdową — nie ma kursu akcji; wpływ newsów ocenia się przez spółki powiązane.

## Uruchomienie automatyczne (GitHub Actions)
Workflow `.github/workflows/market-report.yml` działa w dni robocze. Dodaj w repozytorium
**Settings → Secrets and variables → Actions** sekrety:

- `ANTHROPIC_API_KEY` — analiza AI (bez niego raport idzie bez sekcji „Analiza”)
- E-mail: `SMTP_HOST`, `SMTP_PORT` (np. 587), `SMTP_USER`, `SMTP_PASSWORD`, `REPORT_EMAIL_TO`,
  opcjonalnie `REPORT_EMAIL_FROM`. Dla Gmaila: `smtp.gmail.com` + hasło aplikacji.
- Telegram: `TELEGRAM_BOT_TOKEN` (od @BotFather), `TELEGRAM_CHAT_ID`.

Ręczne uruchomienie: zakładka **Actions → Raporty rynkowe → Run workflow** (można wybrać tryb).
Uwaga: harmonogram GitHub Actions działa tylko z domyślnej gałęzi repozytorium.

## Lokalnie
```bash
pip install -r market_reporter/requirements.txt
python -m market_reporter --mode premarket --dry-run   # wypisze raport, nic nie wyśle
python -m pytest market_reporter/tests
```
Raporty zapisują się w `reports/` (HTML + TXT), stan porównawczy w `state/`.
Listy zapytań, tickerów i serii FRED zmienisz w `market_reporter/config.py`.

Materiał informacyjny — nie stanowi rekomendacji inwestycyjnej.
