# Uruchomienie na własnym komputerze (alerty 24/7)

Agent działa w pętli na Twoim komputerze: co 10 minut zbiera wiadomości, notowania i wypowiedzi,
ocenia je i wysyła **tylko istotne alerty** oraz odprawy (08:00, 13:00, 15:15, 16:00, 22:15) na Telegram.

**Działa tylko, gdy komputer jest włączony, nie śpi i ma internet.** Po każdej przerwie agent sam napisze,
ile godzin nie monitorował.

## Jednorazowa konfiguracja

1. **Python 3.11 lub nowszy** – z python.org (Windows: zaznacz „Add Python to PATH”).
2. **Pobierz projekt**: w IntelliJ *File → New → Project from Version Control* i wklej adres repozytorium,
   gałąź `claude/keen-gates-1fl210` (albo `master` po połączeniu).
3. **Telegram** (alerty na telefon):
   - w Telegramie napisz do **@BotFather** → `/newbot` → dostaniesz token (`TELEGRAM_BOT_TOKEN`);
   - napisz cokolwiek do swojego nowego bota, potem otwórz w przeglądarce
     `https://api.telegram.org/bot<TOKEN>/getUpdates` i odczytaj `"chat":{"id": ...}` (`TELEGRAM_CHAT_ID`).
4. **Klucz Claude API** – z console.anthropic.com (`ANTHROPIC_API_KEY`). To płatne według zużycia.
5. Skopiuj `.env.example` jako `.env` i wpisz powyższe wartości.

## Start

- **Windows:** dwuklik `start-agent.bat`
- **macOS / Linux:** `./start-agent.sh`
- **IntelliJ:** zakładka Terminal → to samo polecenie. (IntelliJ potrzebuje wtyczki Python;
  darmowy PyCharm ma ją od razu.)

Po starcie dostaniesz na Telegram wiadomość „agent wystartował”. Okno z programem musi zostać otwarte.
Zatrzymanie: `Ctrl+C`.

## Pytania i screenshoty do Charliego (z telefonu)

Gdy agent działa, możesz pisać do swojego bota na Telegramie:

- **pytanie**, np. „Dlaczego NVDA dziś spada?”;
- **screenshot** z XTB lub TradingView (jako zdjęcie), z podpisem albo bez;
- `/krotko <pytanie>` – sam wniosek; `/pelny <pytanie>` – pełny raport; `/status` – czy agent działa.

Charlie odpowiada tylko Tobie (sprawdza `TELEGRAM_CHAT_ID`) i tylko na podstawie danych zebranych przez agenta –
**nie przegląda internetu na żywo**, więc o świeżym wydarzeniu spoza obserwowanych źródeł może nie wiedzieć.
Screenshot jest wysyłany do Claude API; nie wysyłaj zrzutów z numerem rachunku lub danymi logowania.
Każde pytanie to osobne, płatne wywołanie API.

## Alerty przy Twoich poziomach kupna i przy spadkach

Poziomy ustawiasz sam, z telefonu, pisząc do bota:

- `/kup ANT 110 10000` – daj znać, gdy Anthropic spadnie do 110 USD lub niżej (kwota w zł jest opcjonalna);
- `/plan` – lista poziomów i ile do nich brakuje; `/usun ANT 110` – usunięcie.

Gdy kurs dojdzie do poziomu, dostaniesz alert z ceną, zmianą dzienną, spadkiem od szczytu, przeliczeniem kwoty
na liczbę akcji i – najważniejsze – z odpowiedzią, **dlaczego spadło**: czy pojawiły się informacje zmieniające
wartość firmy, czy to tylko nastroje. Poziom zgłasza się raz; ponownie dopiero, gdy kurs wróci 3% powyżej.

Dodatkowo agent sam zgłasza, gdy obserwowana spółka spadnie o 10, 20, 30, 40 lub 50% od szczytu z 12 miesięcy.

To przypomnienia o Twoim planie, nie rekomendacje: agent nie wie, czy kurs odbije, i niczego nie kupuje.
Notowania są opóźnione ok. 15 minut, a skan odbywa się co 10 minut – przy gwałtownym ruchu alert przyjdzie z opóźnieniem.

## Notowania i wykresy na żywo (opcjonalnie)

XTB **nie ma już API** – wyłączyło je 14 marca 2025 r. i nie zapowiedziało następcy, więc
do XTB nie da się podłączyć. Kupujesz w XTB jak dotąd, a agent bierze ceny z osobnego
źródła danych (bez logowania do rachunku maklerskiego).

Bez żadnego klucza agent używa Yahoo Finance (dane opóźnione). Żeby mieć świeższe ceny
akcji z USA, wpisz w `.env` klucz jednego z dostawców:

| Dostawca | Co wpisać w `.env` | Na co uważać |
|---|---|---|
| Alpaca (zalecany) | `ALPACA_KEY_ID`, `ALPACA_SECRET_KEY` | Darmowy plan daje ceny z giełdy IEX (część obrotu, nie cały rynek). |
| Twelve Data | `TWELVEDATA_API_KEY` | Darmowy plan: 800 zapytań na dobę, więc agent odświeża ceny rzadziej. |

**Ceny na żywo (co sekundę).** Z kluczami Alpaca agent pyta o ceny raz na sekundę – to 60 zapytań
na minutę przy limicie 200 w darmowym planie. Panel (`http://localhost:8765/`) pokazuje wtedy kartę
„Na żywo” z wykresem ostatnich 15 minut, a alert przy Twoim poziomie kupna wychodzi w ciągu sekundy,
a nie przy następnym skanie. Rzadszy odczyt: `LIVE_INTERVAL_SEC=5` w `.env`; wyłączenie: `LIVE=0`.
Z Twelve Data tryb na żywo nie działa (limit 8 zapytań na minutę).

Ceny i limity dostawców się zmieniają – sprawdź aktualny cennik na ich stronach przed założeniem konta.
Indeksy, kontrakty, waluty i krypto zostają w Yahoo. Gdy dostawca nie odpowie, agent sam wraca do Yahoo.

## Świat technologii, wykresy, fundusze, debiuty

Bez żadnego klucza (Yahoo Finance: darmowe, opóźnione, odświeżane co 30 minut):

- **Zakładka „Świat”** – ok. 90 spółek technologicznych z Ameryki, Europy, Azji i reszty świata, pogrupowanych
  w branże: AI, półprzewodniki, mikrokontrolery, maszyny do produkcji chipów, cyberbezpieczeństwo,
  oprogramowanie, internet, sprzęt, gry, fintech. Kurs w walucie lokalnej, zmiana dzienna i miesięczna,
  odległość od szczytu z 12 miesięcy, średnie dla regionów i branż.
- **Fundusze ETF pod lupą** – fundusze technologiczne ze zwrotem za miesiąc, kwartał i rok. Fundusze z USA
  zwykle nie są dostępne dla inwestora indywidualnego z UE; na liście są też odpowiedniki UCITS.
- **Zakładka „Spółka”** – panel jednej spółki. Wykres liniowy (świece jako opcja) z interwałami od 1 minuty
  do miesiąca, zakresami do 10 lat i własnymi datami; powiększanie, przesuwanie, pełny ekran, skala procentowa
  i logarytmiczna. Na wykresie: numerowane wydarzenia (dokumenty, alerty, wypowiedzi), Twoje scenariusze wyceny,
  poziomy kupna, średnia cena zakupu i – z kluczami Alpaca – cena na żywo. Możesz nałożyć do 4 innych spółek lub
  indeksów. Pod wykresem są liczby dla widocznego okresu i przycisk „Wyjaśnij ten wzrost lub spadek” (z odsłuchem).
  Interwały minutowe i godzinne, wyjaśnienia oraz zakładka „Charlie” działają tylko w panelu lokalnym
  (`http://localhost:8765/`), bo korzystają z agenta na Twoim komputerze.
- **Kalendarz** – oprócz Fed i danych makro: terminy wyników kwartalnych wszystkich spółek z listy oraz
  nadchodzące debiuty giełdowe (IPO) z kalendarza Nasdaq. Terminy IPO są oczekiwane, nie pewne.
- **Odprawy** (08:00, 13:00, 15:15, 16:00, 22:15) dostają skrót całego sektora: branże, największe ruchy, fundusze.

Listę spółek i funduszy zmieniasz w `market_reporter/world.json` (symbole w formacie Yahoo, np. `SAP.DE`,
`2330.TW`). Symbol bez danych jest pomijany i wypisany na dole zakładki „Świat”.
Poziom kupna działa dla całej listy: `/kup SAP.DE 180` (cena w walucie giełdy).

**Poranny raport (Morning Intelligence).** O 08:00 odprawa odpowiada na 9 pytań (świat, decyzje państw,
kapitał, technologia, kontrakty, IPO, Twoje spółki, wartość, błędy) i ma wersję do odsłuchu: 15 s, 60 s, 3 min
(czyta lektor Twojego telefonu lub przeglądarki). Zakładka „Decyzja” ma „Kartę decyzji” z argumentami za i przeciw.
Komendy do bota: `/dlaczego NVDA` (skąd ruch kursu), `/decyzja ANT` (karta decyzji na żądanie).

**Czy kupić jutro rano?** Wieczorem napisz do bota `/pelny ANT` – dostaniesz fakty, ryzyka i scenariusze.
Przejdź listę kontrolną w zakładce „Decyzja”, a jeśli chcesz kupić taniej niż dziś, ustaw `/kup ANT 110`.
Agent nie powie „kup” ani „nie kupuj” – decyzja jest Twoja.

Alpha Vantage: darmowy klucz pozwala tylko na 25 zapytań dziennie, czyli za mało na taką listę;
płatne plany zaczynają się od ok. 50 USD miesięcznie (sprawdź aktualny cennik). Dlatego ten widok
korzysta z Yahoo.

## Godziny ciszy

Wpisz w `.env` np. `QUIET_HOURS=23-7` (czas polski). Zwykłe alerty z nocy przyjdą rano jednym zestawieniem.
Alert Twojego poziomu kupna i komunikaty o problemach agenta przychodzą zawsze od razu.

## Żeby komputer nie zasypiał

- **Windows:** Ustawienia → System → Zasilanie → „Uśpij po”: *Nigdy* (przy zasilaniu z sieci).
- **macOS:** Ustawienia systemowe → Energia → wyłącz automatyczne usypianie; albo uruchom przez
  `caffeinate -i ./start-agent.sh`.
- Zamknięcie pokrywy laptopa zwykle usypia komputer – zmień to w ustawieniach zasilania albo nie zamykaj.

## Panel w przeglądarce (opcjonalnie)

Alerty działają bez tego. Jeśli chcesz też ekran z wyceną, radarem i portfelem:

```bash
cd web && npm install && npm run build     # wymaga Node.js 20+
```

Po ponownym starcie agenta panel jest pod adresem http://localhost:8765/ (tylko na tym komputerze).

## Co warto wiedzieć

- Uruchamiaj **jedną** kopię agenta. Jeśli działa też wersja w GitHub Actions, alerty będą podwójne –
  wyłącz workflow „Rational Investor” w zakładce Actions.
- Notowania z Yahoo są opóźnione ok. 15 minut; to nie jest system do handlu co do sekundy.
- Koszt Claude API zależy od liczby wiadomości; limity ustawisz w `.env` (`RADAR_MAX_PER_DAY`).
- Agent niczego nie kupuje ani nie sprzedaje. Wysyła informacje – decyzja należy do Ciebie.
