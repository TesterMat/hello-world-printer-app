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
│               CNBC, Fed                    │       │  Dzisiaj · Kalendarz · Spółki ·     │
│  market.py    Yahoo Finance (opóźnione),   │ JSON  │  Wycena · Radar · Decyzja · Portfel │
│               FRED (stopy, CPI, PPI, ...)  │──────▶│  · Kalkulator · Alerty              │
│  sec.py       SEC EDGAR: CIK, nazwa prawna,│ data/ │  Portfel/ustawienia: tylko w        │
│               giełda, 8-K, 10-Q, Form 4... │latest │  przeglądarce (localStorage)        │
│  fundamentals reverse DCF, marże, FCF      │ .json └─────────────────────────────────────┘
│  calendar_events FOMC, BLS (CPI/PPI/praca),│
│               wyniki spółek                │──▶ Telegram / e-mail:
│  scanner.py   alert: co? dlaczego ważne?   │     alerty (tylko istotne) + odprawy
│               wartość czy nastroje?        │
│  briefing.py  odprawy 08:00 13:00 15:15    │
│               16:00 22:15 (czas PL)        │
│  radar/       RADAR wypowiedzi (pkt 16) –  │──▶ data/radar.json
│               osoby, deklaracje, reakcja,  │
│               powiązania, wydarzenia       │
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

### Stan względem specyfikacji „Global Intelligence 24/7” (42 rozdziały)

Pełna specyfikacja: [docs/Rational_Investor_MASTER.html](docs/Rational_Investor_MASTER.html).
✅ działa · 🟡 częściowo · ⬜ jeszcze nie.

| Rozdział | Stan | Uwagi |
|---|---|---|
| 5 Konstytucja, 35 Weryfikacja informacji | ✅ | „Brak zweryfikowanych danych” zamiast zmyśleń; weryfikacja cytatów w kodzie; tożsamość spółki z SEC (CIK, giełda) |
| 6 Dashboard | ✅ | karta „Wartość czy emocje?”, odprawa, rynek, wydarzenia, alerty, stan źródeł |
| 7 Globalny monitoring | 🟡 | USA + indeksy, VIX, waluty, surowce; **co 15 min w dni robocze 7–24 czasu PL, nie 24/7** (patrz niżej) |
| 8 Kalendarz | 🟡 | FOMC, CPI, PPI, rynek pracy, PKB, wyniki, zapowiedzi, własne wydarzenia; brak konsensusu, EBC/NBP, wygasania opcji |
| 9 Radar wypowiedzi | ✅ | bez X, LinkedIn i transkrypcji (płatne / brak legalnego dostępu) |
| 10–11 Fundamenty i wycena | 🟡 | DCF 3 scenariusze, reverse DCF, wrażliwość; brak porównania konkurentów i ROIC |
| 12–13 Kompetencje, wzrost ponad rynek | 🟡 | rejestr wiarygodności zarządu + kalkulator „Ponad rynek”; brak automatycznych benchmarków branżowych |
| 14 Radar monetarny | 🟡 | USA z FRED (stopy, M2, bilans Fed, CPI, PPI, PKB); brak EBC, NBP, Chin, Japonii |
| 15 Psychologia, 16 Prognozy reakcji | ⬜ | wymaga danych o opcjach i nastrojach oraz kalibracji na historii; bez tego nie podajemy wskaźnika |
| 17–19 Podaż i popyt, lock-upy, indeksy | 🟡 | kalkulator na liczbach wpisanych z prospektu; dokumenty 424B4 i Form 4 z SEC; brak automatycznego odczytu warunków lock-upu |
| 20 Wykrywanie spekulacji | 🟡 | odchylenie ceny od wartości + werdykt wartość / emocje |
| 21 Anti-Stupidity Engine, 26 Dziennik | ✅ | zakładka Decyzja: 12 kryteriów, ostrzeżenia (FOMO, brak marginesu, brak warunków unieważnienia), dziennik także decyzji „nie robię nic” |
| 22 Portfel | 🟡 | gotówka, pozycje, koncentracja, ekspozycja walutowa, scenariusze spadku, limity; brak korelacji i importu transakcji |
| 23–24 Kalkulator XTB, transze | ✅ | stawki wpisujesz z aktualnej tabeli opłat – nie zakładamy cennika |
| 25 Powiadomienia | 🟡 | Telegram / e-mail z deduplikacją; brak push w aplikacji i ciszy nocnej |
| 27–28 Charlie AI, zespół analityków | ⬜ | rozmowa na żywo wymaga stałego serwera (klucz API nie może trafić do przeglądarki) |
| 29 UX/UI | ✅ | PWA, ciemny motyw, telefon i komputer |
| 30, 32, 34 Architektura, baza, automatyzacja | 🟡 | dziś: GitHub Actions + pliki JSON; docelowo FastAPI + PostgreSQL + kolejki (wariant rozszerzony niżej) |
| 36 Bezpieczeństwo | 🟡 | sekrety tylko w GitHub Secrets, brak dostępu do brokera; brak logowania – strona jest publiczna, a portfel i dziennik zostają w przeglądarce |
| 37–38 Testy, pomiar skuteczności | 🟡 | testy jednostkowe wzorów i potoku; brak backtestów i archiwum prognoz |

### Wersja 3.0 specyfikacji (64 moduły) – co doszło

Specyfikacja: [docs/Rational_Investor_3_MASTER.html](docs/Rational_Investor_3_MASTER.html). Względem tabeli wyżej:

| Moduł 3.0 | Stan | Uwagi |
|---|---|---|
| 27 Charlie AI, 43 Snap & Analyze | 🟡 | pytania i screenshoty przez Telegram w trybie lokalnym; bez wyszukiwania w internecie na żywo, bez głosu |
| 58 Pięć filarów | 🟡 | każdy alert opisuje wpływ przez politykę, kapitał, technologię, ekonomię i psychologię – tylko tam, gdzie są dowody |
| 53 Contract Intelligence, 55 Contract-to-Valuation | 🟡 | alert rozróżnia list intencyjny / umowę ramową / podpisany kontrakt / limit zamówień; kalkulator wpływu na wycenę. Bez czytania pełnych umów |
| 49 Technology Intelligence, 50 Political Intelligence | 🟡 | szersze zapytania (chipy, centra danych, kontrole eksportu, CHIPS Act, EU AI Act, Tajwan) i notowania ASML, TSMC, AMD, Broadcom, Meta, Oracle |
| 62 Real Growth Attribution | 🟡 | kalkulator wzrostu realnego |
| 44–47 Analiza przyczynowa i historia decyzji | ⬜ | wymaga trwałej bazy wydarzeń i dłuższej historii cen |
| 52 Document Intelligence (PDF, OCR, wersje) | ⬜ | dziś tylko komunikaty 8-K, Form 4 i sekcje 10-K |
| 51, 56, 59–61, 63 Państwa, strategie, rotacja kapitału | ⬜ | wymaga danych IMF / Eurostat / zamówień publicznych |
| Głos (STT / TTS) | ⬜ | Telegram potrafi odczytać wiadomość funkcją telefonu; własnej syntezy mowy nie ma |

### Monitoring 24/7 – stan faktyczny

Są dwa sposoby uruchomienia. **Lokalnie** (zalecane, [LOKALNIE.md](LOKALNIE.md)): agent skanuje co 10 minut całą dobę,
dopóki Twój komputer jest włączony, nie śpi i ma internet; po przerwie sam zgłasza, ile nie monitorował.
**GitHub Actions**: co 15 minut w dni robocze (ok. 7:00–24:00 czasu polskiego), bez nocy i weekendów, bez Charliego.

| Wariant | Co daje | Czego wymaga |
|---|---|---|
| Ekonomiczny (obecny) | skan co 15 min w dni robocze, 0 zł za hosting | nic poza kluczem Claude API |
| Rozszerzony | skan co kilka minut całą dobę i w weekendy, asystent Charlie, powiadomienia push, logowanie | mały stały serwer (VPS lub Fly.io / Railway), PostgreSQL (np. Supabase), kolejka zadań |
| Profesjonalny | notowania w czasie rzeczywistym, transkrypcje konferencji, X | płatne licencje danych (Polygon/Massive, FMP, X API) |

Ceny hostingu i API trzeba sprawdzić w dniu wdrożenia – nie podajemy ich z pamięci.

### Następne etapy
1. Przeniesienie agenta na stały serwer (wariant rozszerzony) – warunek dla 24/7, Charliego i push.
2. Asystent Charlie i zespół analityków AI.
3. Radar monetarny poza USA (EBC, NBP) i konsensus w kalendarzu.
4. Archiwum prognoz i backtesting – dopiero potem wskaźnik nastrojów i scenariusze reakcji rynku.

### Ograniczenia, o których trzeba wiedzieć
- **Notowania z Yahoo Finance są opóźnione** (zwykle ~15 min) i pochodzą z nieoficjalnego interfejsu.
  Do handlu w czasie rzeczywistym potrzebny jest płatny dostawca (niżej).
- Nagłówki z agregatorów są oznaczone jako niezweryfikowane.
- Harmonogram GitHub Actions może się spóźniać o kilka–kilkanaście minut.
- Repozytorium i strona na GitHub Pages są **publiczne**. Dane rynkowe i odprawy może zobaczyć każdy,
  kto zna adres. Ustawienia kalkulatora i wyceny zostają tylko na Twoim urządzeniu.

## RADAR wypowiedzi (punkt 16)

Moduł `market_reporter/radar/`, zakładka **Radar** w aplikacji. Sprawdza nie tylko, co ludzie mówią,
ale też, czy ich działania i wyniki to potwierdzają.

| Wymaganie | Jak działa |
|---|---|
| Kogo monitorujemy | Lista startowa (`radar/people.json`: Amodei, Huang, Altman, Pichai, Jassy, Nadella, Musk, Zuckerberg, Su) + **automatycznie** członkowie zarządów i rad nadzorczych oraz duzi akcjonariusze ze zgłoszeń SEC Form 4 + funkcje bez stałych nazwisk (prezes Fed, członkowie FOMC, Biały Dom, regulatorzy, analitycy banków) |
| Źródła | Oficjalne RSS (Fed: przemówienia, zeznania, komunikaty; blogi i newsroomy spółek), SEC 8-K z komunikatami wynikowymi (EX-99), Google News, YouTube Data API (opcjonalnie, klucz `YOUTUBE_API_KEY`). Pełna treść pobierana tylko z domen oficjalnych |
| **Niedostępne** (pokazywane w zakładce Źródła) | **X/Twitter** – płatne API; **LinkedIn** – brak publicznego API, scraping łamałby regulamin; **transkrypcje konferencji wynikowych** – licencjonowane (np. FMP, S&P), zamiast nich komunikaty z 8-K; **pełna treść podcastów i TV** – bez legalnego dostępu do transkrypcji, monitorujemy tylko tytuły i opisy |
| Analiza (13 punktów) | Claude: kto, stanowisko, kiedy i gdzie, co powiedział, cytaty z tłumaczeniem, kontekst, co nowego, zmiana deklaracji, dane czy obietnice, wpływ na cenę i na wartość, argumenty przeciwne, co potwierdzić. Warstwy: **fakty / deklaracje zarządu / opinie / interpretacja AI** |
| Bez wymyślonych cytatów | Każdy cytat jest sprawdzany w kodzie: musi występować dosłownie w tekście źródła, inaczej jest odrzucany. Wypowiedzi znane tylko z nagłówka są oznaczone „tylko nagłówek” |
| Wiarygodność zarządu | Konkretne obietnice (przychody, marże, produkty, terminy) trafiają do rejestru i są rozliczane z danymi z raportów SEC (XBRL). Sygnały: powtarzające się niespełnione obietnice, zmiany narracji, **sprzedaż akcji poza planem 10b5-1 do 30 dni po optymistycznej wypowiedzi** |
| Reakcja rynku | Cena przed publikacją i po 5 min, 15 min, 1 h, 1 dniu, 1 tygodniu – dla spółki, ETF-u sektorowego i SPY, z nadwyżką względem rynku; spread w chwili wykrycia. Zawsze z zastrzeżeniem, że to korelacja, nie przyczynowość |
| Wycena | Propozycja: poprzednia wycena, nowa, zmienione założenia, przyczyna, niepewność, cena, margines bezpieczeństwa. **Nigdy nie stosowana automatycznie**; kod blokuje zmianę, gdy wypowiedź zmienia tylko nastroje albo nie zawiera nowych danych. W module Wycena możesz ją zastosować jednym przyciskiem |
| Powiązania | Mapa klientów, dostawców, konkurentów i partnerów z 10-K / prospektu – tylko relacje potwierdzone dosłownym cytatem z dokumentu; plus najwięksi instytucjonalni akcjonariusze |
| Alerty | Tylko istotne (pewność ≥ `RADAR_MIN_CONFIDENCE`, domyślnie 55%), odpowiadają na 3 pytania; ta sama historia z wielu źródeł = jeden alert z listą źródeł |
| Kalendarz | Wyniki, FOMC, zapowiedziane wywiady/konferencje wyłowione z wiadomości, Twoje wydarzenia z `market_reporter/events.json`. Przypomnienie ok. 1 h przed (Telegram/e-mail) i plik .ics do kalendarza telefonu; 2–48 h po wydarzeniu automatyczna analiza |

## Koszty i alternatywy

| Element | Koszt | Uwagi |
|---|---|---|
| GitHub Actions + Pages | 0 zł | repozytorium publiczne |
| RSS, SEC EDGAR, FRED, BLS, Fed | 0 zł | oficjalne / publiczne |
| Yahoo Finance (yfinance) | 0 zł | dane opóźnione, bez gwarancji |
| Claude API (odprawy + skaner) | szacunkowo 1–3 USD/dzień | zależnie od liczby nowych newsów; bez klucza aplikacja działa bez analizy AI |
| Claude API (RADAR) | dodatkowo szacunkowo 2–6 USD/dzień przy limicie 60 analiz | limity `RADAR_MAX_PER_DAY` (60) i `RADAR_MAX_PER_RUN` (8); zmniejsz, by obniżyć koszt |
| YouTube Data API | 0 zł (limit 10 000 jednostek/dzień) | opcjonalne; zapytanie co 2 h |
| Transkrypcje konferencji (opcja) | np. FMP od ok. 20–30 USD/mies. | dziś zastąpione komunikatami 8-K |
| X API (opcja) | plany płatne, od ok. 200 USD/mies. | dziś wypowiedzi z X tylko pośrednio, przez agencje |
| Dane czasu rzeczywistego (opcja) | Finnhub, Polygon/Massive, FMP, Alpha Vantage: od darmowych planów z limitami do kilkudziesięciu USD/mies. | do podpięcia w kolejnym etapie |

## Uruchomienie

1. **Połącz gałąź z `master`.** Harmonogram i GitHub Pages działają tylko z gałęzi domyślnej.
2. **Settings → Pages → Source: GitHub Actions.**
3. **Settings → Secrets and variables → Actions → Secrets:**
   - `ANTHROPIC_API_KEY` – analiza AI;
   - `SEC_USER_AGENT` – SEC wymaga nazwy i e-maila, np. `RationalInvestor twoj@email.pl`;
   - Telegram: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (najlepszy do alertów);
   - albo e-mail: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `REPORT_EMAIL_TO`.
4. Opcjonalnie: sekret `YOUTUBE_API_KEY`; **Variables** → `ALERT_MIN_CONFIDENCE` (domyślnie 60),
   `RADAR_MIN_CONFIDENCE` (55), `RADAR_MAX_PER_DAY` (60), `RADAR_MAX_PER_RUN` (8).
   Własne wydarzenia (wywiady, konferencje) dopisz do `market_reporter/events.json`.
5. **Actions → Rational Investor → Run workflow** (możesz wymusić odprawę). Aplikacja będzie pod adresem
   `https://<użytkownik>.github.io/hello-world-printer-app/`.

Lokalnie:
```bash
pip install -r market_reporter/requirements.txt
python -m market_reporter --mode cycle --dry-run --force --briefing morning --data web/out/data/latest.json
cd web && npm install && npm run build && npx serve out   # lub: npm run dev
python -m pytest market_reporter/tests
```

## Rational Investor 4.0 – moduły 65–76 (stan)

| Moduł | Stan | Co działa / czego brakuje |
|---|---|---|
| 65 IPO Radar | częściowo | Kalendarz nadchodzących debiutów (Nasdaq) + wiadomości o IPO z oceną statusu (plotka / zgłoszenie / termin / odroczenie). Brak śledzenia samych dokumentów S-1/F-1 i roadshow. |
| 66 Pre-IPO | nie | Brak wiarygodnego darmowego źródła danych o spółkach prywatnych; tylko nagłówki o rundach finansowania. |
| 67 Wycena IPO | nie | Wymaga automatycznego czytania prospektów. |
| 68 Post-IPO | częściowo | Dla obserwowanych spółek: dokumenty SEC, wyniki, alerty; lock-upy i free float tylko z kalkulatora i danych Yahoo. |
| 69 Daily Decision Briefing | tak | Odprawy: co się zmieniło, argumenty za i przeciw, czy dane wystarczają – dla każdej obserwowanej spółki. Bez portfela i horyzontu (są tylko w przeglądarce). |
| 70 Tomorrow Intelligence | tak | Pole „Najbliższa sesja” w każdej odprawie, w tym wieczornej 22:15 i porannej 08:00. |
| 71 Why Is This Stock Moving | częściowo | `/dlaczego TICKER` w Telegramie: zmiany dzień/miesiąc/kwartał/rok, tło branży, wydarzenia. Brak okresów 5 min, 1 h, 5 lat i dowolnych dat. |
| 72 Attribution | nie | – |
| 73 Expectations vs Reality | częściowo | Reverse DCF i konsensus z Yahoo w danych spółek; brak osobnego silnika rewizji prognoz. |
| 74 Opportunity Scanner | nie | Zakładka „Świat” pozwala porównać spadki, ale nie ocenia jakości biznesu. |
| 75 Contagion | częściowo | Skaner wymienia dostawców/konkurentów dotkniętych wydarzeniem i oznacza hipotezy. Brak mapy powiązań z danymi. |
| 76 Decision Dashboard | tak | „Karta decyzji” w zakładce Decyzja i `/decyzja TICKER`; raport głosowy 15 s / 60 s / 3 min w „Morning Intelligence”. |

## Rational Investor 5.0 – moduły 77–90 (stan)

| Moduł | Stan | Co działa / czego brakuje |
|---|---|---|
| 77 Wykres liniowy/obszarowy | tak | Domyślnie linia z wypełnieniem, bez wskaźników technicznych; świece jako opcja. |
| 78 Interwały i zakresy | częściowo | 1m, 5m, 15m, 30m, 1h (tylko panel lokalny, Yahoo, opóźnione; minutowe z ok. 5 dni), 1D, 1W, 1M z 10 lat; zakresy do MAX i własne daty. Brak 2h, 4h i „od IPO”. |
| 79 Nawigacja | tak | Powiększanie, przesuwanie, gesty, kółko myszy, skala osi, pełny ekran, reset, kursor z ceną i datą, zapamiętany widok, skala liniowa/procentowa/logarytmiczna. Suwak zakresu zastąpiony polami dat. |
| 80 Analiza zakresu | częściowo | Statystyki widocznego okresu (zmiana, maks., min., wolumen, obsunięcie, zwrot na tle porównywanych) i przycisk „Wyjaśnij ten wzrost lub spadek”. Zaznaczanie palcem = ustawienie widoku. |
| 81 Wydarzenia na wykresie | częściowo | Numerowane punkty: dokumenty SEC, alerty skanera, wypowiedzi z RADARU, decyzje Fed. Tylko dla obserwowanych spółek i od chwili uruchomienia agenta. |
| 82 Cena a wartość | częściowo | Linie: Twoje trzy scenariusze wyceny, poziomy kupna, średnia cena zakupu. Bez historycznej wartości (nie odtwarzamy jej wstecz). |
| 83 Sesje | częściowo | Status sesji w USA z kalendarza giełdowego (święta, skrócone dni), premarket i after-hours. Brak godzin giełd spoza USA i godzin brokera. |
| 84 Dane rynkowe | częściowo | Cena, zmiana, otwarcie, maks., min., wolumen, status danych; kapitalizacja i spread tylko dla obserwowanych spółek. |
| 85 Porównanie | częściowo | Do 4 spółek lub indeksów na jednym wykresie, wspólny punkt startu. Tylko ceny (bez dywidend i wyników finansowych). |
| 86 Panel spółki | częściowo | 4 zakładki zamiast 15: Notowania, Fakty, Wartość, Charlie. |
| 87 Wykres na głos | tak | Wyjaśnienie okresu można odsłuchać (lektor urządzenia). |
| 88 Replay historyczny | nie | – |
| 89 Adaptive Market Intelligence | nie | – |
| 90 Infrastruktura wykresów | częściowo | TradingView Lightweight Charts (licencja Apache 2.0, wymagane oznaczenie – jest na wykresie), pamięć podręczna 60 s, agregacja tygodni i miesięcy, brak interpolacji. Brak WebSocket (cena na żywo przez odpytywanie co sekundę). |

## Projekt UX 5.0 (stan wdrożenia)

Wdrożone: paleta (tło #080D17, panele #111827, karty #1E293B, cena niebieska, wartość fioletowa, wydarzenia
bursztynowe), stały panel boczny na komputerze i dolny pasek na telefonie, pulpit z kapitałem, gotówką, ekspozycją
i stanem monitoringu, panel spółki z 8 zakładkami (Notowania, Przegląd, Fakty, Wartość, Zarząd, Kalendarz,
Moja pozycja, Charlie). Niewdrożone: zakładki pięciu filarów i konkurencji per spółka, podgląd PDF z cytatami,
14 z 20 wykresów analitycznych (m.in. przychody/FCF, marże, zadłużenie, podaż pieniądza, sentyment),
ekran ustawień, testy end-to-end, baza PostgreSQL i WebSocket.

## Rational Investor PWA – moduły 91–98 (stan)

| Moduł | Stan | Co działa / czego brakuje |
|---|---|---|
| 91 Bez logowania | tak | Aplikacja nie ma kont; ustawienia, wyceny, portfel i dziennik są zapisane w przeglądarce. Nie synchronizują się między urządzeniami. |
| 92 Tylko do odczytu | tak | Brak przycisków kupna i sprzedaży, zleceń i połączenia z rachunkiem. Poziomy kupna to przypomnienia. |
| 93 PWA | tak | Manifest, service worker, ikona, tryb samodzielny; offline pokazuje ostatnio pobrane dane z datą i oznaczeniem „nieaktualne”. |
| 94 Backend autonomiczny | częściowo | Działa bez otwartej aplikacji: lokalnie, gdy komputer jest włączony, albo w GitHub Actions co 15 min w dni robocze. Nie jest to serwer 24/7. |
| 95 Kategorie sygnałów | tak | Każdy sygnał skanera ma jedną z 16 kategorii, poziom niepewności, źródła, argumenty przeciwne i spółki; filtr w zakładce Alerty. |
| 96 Powiadomienia | częściowo | Telegram (działa przy zamkniętej aplikacji, na każdym urządzeniu), godziny ciszy z porannym zestawieniem, bez powtórek, historia w Alertach. Brak Web Push. |
| 97 Odprawy dzienne | tak | Pięć odpraw dziennie i pytania do Charliego (Telegram, panel lokalny). |
| 98 Bezpieczny dostęp | częściowo | Klucze tylko po stronie agenta; lokalne API słucha wyłącznie na 127.0.0.1, limit 30 pytań do AI na godzinę. Wersja na GitHub Pages jest publiczna dla każdego, kto zna adres. |

## Powiadomienia i WhatsApp – moduły 99–108 (stan)

| Moduł | Stan | Co działa / czego brakuje |
|---|---|---|
| 99 WhatsApp | zrobione, niesprawdzone na żywo | Oficjalne Cloud API, szablon `ri_alert`, limit dzienny. Format żądania napisany z dokumentacji, bez próby na prawdziwym koncie Meta. |
| 100 Alerty ceny | częściowo | Progi 1–20% od zamknięcia, reguły własne (okresy, cena zakupu, szczyt, cena odniesienia, poziom). Okresy do 1 h wymagają cen na żywo. Splity: ceny dzienne Yahoo są skorygowane; zmiana powyżej 40% dostaje ostrzeżenie zamiast alertu krytycznego. Brak osobnych reguł dla sesji przed- i posesyjnej - alert tylko podaje, w jakiej sesji padł. |
| 101 Alerty wartości | częściowo | Reaguje na zmianę danych finansowych z Yahoo (przychody, marża, akcje, gotówka, dług). Nie przelicza wyceny automatycznie po kontraktach ani zmianach politycznych - te trafiają jako propozycje RADARU. |
| 102 Pięć filarów | tak | Każdy sygnał skanera opisuje filary, dla których są dowody, i powiązane spółki. |
| 103 IPO i wydarzenia | częściowo | Nowe debiuty, zmiana terminu lub przedziału ceny, nowe terminy wyników. Lock-upy, emisje i zmiany indeksów tylko ze skanera wiadomości - brak osobnego źródła. |
| 104 Dwa etapy | tak | Szybki alert z „przyczyna nieustalona”, potem analiza AI w kolejnym cyklu (od 3%). |
| 105 Priorytety | tak | Trzy poziomy, bez powtórek przez 24 h, limit na godzinę, godziny ciszy, ponowne uzbrajanie progów. |
| 106 Raporty | tak | Odprawy o 08:00, 13:00, 15:15, 16:00 i 22:15, godziny do zmiany w `BRIEFING_TIMES`. Na WhatsApp idzie skrót i link. |
| 107 Linki | tak | Link do panelu spółki, alertów lub kalendarza; w adresie jest tylko symbol spółki. Wymaga `APP_URL`. |
| 108 Infrastruktura | częściowo | Kolejka w pliku, ponawianie, statusy z webhooka, historia, stan kanałów, limit kosztów. Web Push działa tylko z panelu lokalnego. Numer i klucze są w `.env` na komputerze albo w sekretach GitHub. |

## Zmienność – moduły 109–120 (stan)

| Moduł | Stan | Co działa / czego brakuje |
|---|---|---|
| 109 Skaner | częściowo | Obejmuje listę z `world.json` (88 spółek, 17 funduszy), nie wszystkie spółki technologiczne świata. Nowe debiuty trzeba dopisać do listy. |
| 110 Zakres dzienny | częściowo | Otwarcie, zamknięcie, maksimum, minimum, zakres, amplituda, zmiana, odległość od maksimum, wolumen, obrót. Spreadu źródło nie podaje. |
| 111 Statystyki | tak | Okna 1–365 sesji (jednostka: sesje): średnia i mediana amplitudy, percentyle, odchylenie stóp zwrotu, duże ruchy, obsunięcie. |
| 112 Powtarzające się zakresy | tak | Granice z 20. i 80. percentyla zamknięć ze 120 sesji; przejścia, czas powrotu, wybicia, nieudane powroty, trwałe opuszczenie. |
| 113 Pory dnia | częściowo | Tylko rynek USA, tylko w panelu lokalnym, z miesiąca świec 15-minutowych. Bez handlu nocnego; wolumen poza sesją bywa w źródle zerowy. |
| 114 Mapa cieplna | częściowo | 20 sesji, filtry branży, regionu i obrotu, sortowanie wg okna. Brak filtra kapitalizacji. Komórka otwiera wykres wokół sesji. |
| 115 Przyczyny | tak | Analiza etapu drugiego rozpisuje pięć filarów i oznacza fakt, hipotezę albo ruch niewyjaśniony. Wymaga klucza AI. |
| 116 Płynność | częściowo | Obrót, dni bez handlu, luki na otwarciu; niska płynność wyklucza z rankingu. Brak spreadu, free floatu i zawieszeń. |
| 117 Symulator | tak | Kapitał, ceny, kurs i koszt przewalutowania, prowizja z minimum i darmowym limitem, spread, poślizg, akcje ułamkowe, próg rentowności. Koszty wpisuje użytkownik. |
| 118 Zmiana zachowania | częściowo | Wykrywa zmianę amplitudy, płynności i opuszczenie zakresu. Wyniki, kontrakty i emisje pokazuje jako wydarzenia, ale nie łączy ich automatycznie ze zmianą zachowania. |
| 119 Alerty | tak | Siedem warunków dla spółek obserwowanych i z planu kupna, przez kolejkę powiadomień (WhatsApp, Telegram). Liczone z danych dziennych, co 6 godzin. |
| 120 Ranking | tak | Do 12 sytuacji dziennie z 12 polami; trafia też do odpraw. Test historyczny bez zaglądania w przyszłość, z kosztem 0,5% i nieudanymi próbami. |

## Silnik decyzyjny – moduły 121–135 (stan)

Zasada: aplikacja nie szuka powodu do inwestowania, tylko sprawdza, czy jest wystarczająco dobry. „Brak działania” jest wynikiem.

| Moduł | Stan | Co działa / czego brakuje |
|---|---|---|
| 121 Status zbiorczy | tak | Okazja warunkowa, obserwuj, neutralnie, unikaj, brak danych - z uzasadnieniem, warunkami, kontrargumentami i datą ważności. Reguły, nie model uczony. |
| 122 Strefa wejścia | częściowo | ±2% wokół dolnej granicy zakresu ze 120 sesji, z porównaniem do wyceny. Katalizatory i koszty wpływają na status, nie na położenie strefy. |
| 123 Częstość powrotów | tak | Próby, przedział 95%, horyzonty 10/20/60 sesji, czas czekania, obsunięcia, nieudane próby. Podobieństwo warunków tylko pod kątem zmienności i płynności. |
| 124 Wartość oczekiwana | tak | Z historii przy co najmniej 10 próbach; inaczej tabela wrażliwości i próg opłacalności. |
| 125 Asymetria | tak | Zysk do celu wobec straty do podważenia, najgorszy przypadek z historii, największa luka. |
| 126 Katalizatory | częściowo | Wydarzenia z kalendarza na 14 dni. „W cenie” to prosta hipoteza z ruchu kursu w 20 sesji. Lock-upy i premiery tylko, jeśli są w kalendarzu. |
| 127 Nadmierna reakcja | częściowo | Porównanie z branżą i Nasdaq 100 oraz z informacjami o wartości. Bez porównania z konkretnymi konkurentami i z makro. |
| 128 Dwa tryby | częściowo | Osobny status krótkoterminowy i inwestycyjny. Tryb inwestycyjny tylko dla spółek z modelem wyceny (obserwowane, USD); ROIC i przewagi konkurencyjnej źródło nie podaje. |
| 129 Wyjście | tak | Cel, poziom podważenia, ponowna analiza, zakaz cichej zamiany nieudanej transakcji w inwestycję. |
| 130 Koszt alternatywny | częściowo | Porównanie z innymi pozytywnymi statusami i z gotówką. Bez rentowności gotówki i innych klas aktywów. |
| 131 Ekspozycja | częściowo | Symulator w zakładce Sygnały: koncentracja, udział technologii, scenariusze strat, kurs walutowy, limit straty. Korelacja tylko z Nasdaq 100, nie między Twoimi pozycjami. |
| 132 Adwokat diabła | tak | Kontrargumenty z reguł zawsze; przed pozytywnym sygnałem krytyka AI, która może go cofnąć (wymaga klucza, najwyżej 2 na przebieg). |
| 133 Dziennik | tak | Każdy pozytywny sygnał z danymi wejściowymi, wersją modelu i późniejszym wynikiem; dni bez działania też. |
| 134 Ocena modelu | częściowo | Trafność na żywo wobec częstości z historii, wynik po kosztach, wstrzymanie po 10 zamkniętych sygnałach ze średnią ujemną. Test historyczny jest kroczący, ale progi reguł nie były strojone ani walidowane na prawdziwych danych. |
| 135 Alerty | tak | Okazja warunkowa, cel osiągnięty, teza podważona, utrata przewagi, dzienny komunikat (także „zachowaj kapitał”). Zmiana samego ryzyka bez zmiany statusu nie wysyła alertu. |
