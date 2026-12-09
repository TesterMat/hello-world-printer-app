# Rational Investor — osobiste centrum analizy inwestycyjnej

> Najważniejsza zasada: **prawdziwość informacji jest ważniejsza niż atrakcyjność prognozy.**
> Każda liczba ma źródło i datę. Gdy danych brak, aplikacja pisze „Brak zweryfikowanych danych”.
> Aplikacja wspiera decyzje, ale nie kupuje, nie sprzedaje i niczego nie nakazuje.

## Architektura

```
GitHub Actions (co 15 min, dni robocze)              GitHub Pages (PWA, telefon + komputer)
┌────────────────────────────────────────────┐       ┌─────────────────────────────────────┐
│ market_reporter (Python)                   │       │ web/ (Next.js + TypeScript +        │
│  news.py      Google News RSS, MarketWatch,│       │       Tailwind, statyczny eksport)  │
│               CNBC, Fed + RADAR wypowiedzi │       │  Dzisiaj · Kalendarz · Spółki ·     │
│  market.py    Yahoo Finance (opóźnione),   │ JSON  │  Wycena · Newsy · Kalkulator ·      │
│               FRED (stopy, CPI, PPI, ...)  │──────▶│  Alerty                             │
│  sec.py       SEC EDGAR: CIK, nazwa prawna,│ data/ │  Portfel/ustawienia: tylko w        │
│               giełda, 8-K, 10-Q, Form 4... │latest │  przeglądarce (localStorage)        │
│  fundamentals reverse DCF, marże, FCF      │ .json └─────────────────────────────────────┘
│  calendar_events FOMC, BLS (CPI/PPI/praca),│
│               wyniki spółek                │──▶ Telegram / e-mail:
│  scanner.py   alert: co? dlaczego ważne?   │     alerty (tylko istotne) + odprawy
│               wartość czy nastroje?        │
│  briefing.py  odprawy 08:00 13:00 15:15    │
│               16:00 22:15 (czas PL)        │
│  Claude API (claude-opus-5-5) – analiza    │
└────────────────────────────────────────────┘
Stan między uruchomieniami (co już widziano, historia alertów i odpraw): cache GitHub Actions.
```

Dlaczego tak: nie wymaga serwera ani płatnego hostingu, klucze API zostają w sekretach GitHub
(po stronie „serwera”), a aplikacja działa na telefonie jak natywna (Safari: Udostępnij → Do ekranu początkowego).

## Co jest w MVP (punkt 15 specyfikacji)

| # | Wymaganie | Stan |
|---|---|---|
| 1 | Lista obserwowanych spółek | ✅ ANT, NVDA, AMZN, GOOGL, MSFT (`market_reporter/watchlist.json`); tożsamość z SEC EDGAR (CIK, nazwa prawna, giełda) |
| 2 | Kalendarz ekonomiczny | ✅ FOMC (federalreserve.gov), CPI/PPI/rynek pracy (BLS), z wyjaśnieniem: co, dlaczego, mechanizm, wzrost/spadek, czy w cenie, co obserwować |
| 3 | Wiadomości i analiza | ✅ RSS + radar wypowiedzi (Amodei, Huang, Altman, Pichai, Jassy, Nadella, Musk, Zuckerberg, Fed); ocena co 15 min |
| 4 | Kalendarz wydarzeń spółek | ⚠️ wyniki kwartalne (Yahoo, oznaczone jako niepotwierdzone) + dokumenty SEC (8-K, 424B4 z warunkami lock-upu, Form 4). Daty lock-upu i zmian indeksów nie są wpisywane automatycznie – tylko z oficjalnego dokumentu |
| 5 | Podstawowa wycena | ✅ DCF w 3 scenariuszach, przedział wartości, reverse DCF („co musiałoby się wydarzyć”), tabela wrażliwości |
| 6 | Kalkulator transakcji | ✅ ±1/2/3/5/10%, PLN i USD, próg rentowności, cena dla +500/1000/2000/5000 zł, rachunek PLN vs USD, konfigurowalne koszty brokera |
| 7 | Codzienna odprawa AI | ✅ 08:00, 13:00, 15:15, 16:00, 22:15 (dni sesyjne NYSE), zaczyna się od „Co muszę dzisiaj wiedzieć?” |
| 8 | Alerty cenowe i informacyjne | ✅ progi cenowe z `watchlist.json`, gwałtowne ruchy (indeksy, VIX, USD/PLN, spółki), istotne newsy |

### Następne etapy (jeszcze niezrobione)
1. **Portfel i zarządzanie kapitałem** (pkt 8): pozycje, transze, koncentracja, scenariusze spadku o 5–50%.
2. **Dziennik decyzji** (pkt 13) i **asystent Charlie** (pkt 11).
3. **Pełny RADAR** (pkt 16): transkrypcje konferencji, rejestr obietnic zarządu i ich realizacji,
   reakcja kursu po 5 min / 15 min / 1 h / 1 dzień.
4. **Podaż i popyt** (pkt 4): automatyczne wyciąganie warunków lock-upu z prospektu 424B4,
   ogłoszenia operatorów indeksów.
5. **Dane w czasie rzeczywistym i powiadomienia push** w samej aplikacji.

### Ograniczenia, o których trzeba wiedzieć
- **Notowania z Yahoo Finance są opóźnione** (zwykle ~15 min) i pochodzą z nieoficjalnego interfejsu.
  Do handlu w czasie rzeczywistym potrzebny jest płatny dostawca (niżej).
- Nagłówki z agregatorów są oznaczone jako niezweryfikowane.
- Harmonogram GitHub Actions może się spóźniać o kilka–kilkanaście minut.
- Repozytorium i strona na GitHub Pages są **publiczne**. Dane rynkowe i odprawy może zobaczyć każdy,
  kto zna adres. Ustawienia kalkulatora i wyceny zostają tylko na Twoim urządzeniu.

## Koszty i alternatywy

| Element | Koszt | Uwagi |
|---|---|---|
| GitHub Actions + Pages | 0 zł | repozytorium publiczne |
| RSS, SEC EDGAR, FRED, BLS, Fed | 0 zł | oficjalne / publiczne |
| Yahoo Finance (yfinance) | 0 zł | dane opóźnione, bez gwarancji |
| Claude API (odprawy + skaner) | szacunkowo 1–3 USD/dzień | zależnie od liczby nowych newsów; bez klucza aplikacja działa bez analizy AI |
| Dane czasu rzeczywistego (opcja) | Finnhub, Polygon/Massive, FMP, Alpha Vantage: od darmowych planów z limitami do kilkudziesięciu USD/mies. | do podpięcia w kolejnym etapie |

## Uruchomienie

1. **Połącz gałąź z `master`.** Harmonogram i GitHub Pages działają tylko z gałęzi domyślnej.
2. **Settings → Pages → Source: GitHub Actions.**
3. **Settings → Secrets and variables → Actions → Secrets:**
   - `ANTHROPIC_API_KEY` – analiza AI;
   - `SEC_USER_AGENT` – SEC wymaga nazwy i e-maila, np. `RationalInvestor twoj@email.pl`;
   - Telegram: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (najlepszy do alertów);
   - albo e-mail: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `REPORT_EMAIL_TO`.
4. Opcjonalnie: **Variables** → `ALERT_MIN_CONFIDENCE` (domyślnie 60).
5. **Actions → Rational Investor → Run workflow** (możesz wymusić odprawę). Aplikacja będzie pod adresem
   `https://<użytkownik>.github.io/hello-world-printer-app/`.

Lokalnie:
```bash
pip install -r market_reporter/requirements.txt
python -m market_reporter --mode cycle --dry-run --force --briefing morning --data web/out/data/latest.json
cd web && npm install && npm run build && npx serve out   # lub: npm run dev
python -m pytest market_reporter/tests
```
