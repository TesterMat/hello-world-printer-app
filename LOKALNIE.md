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
