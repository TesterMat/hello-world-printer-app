# market_reporter — backend agenta Rational Investor

Opis całości, uruchomienie i koszty: [../RATIONAL_INVESTOR.md](../RATIONAL_INVESTOR.md).

| Plik | Rola |
|---|---|
| `cycle.py` | jeden cykl co 15 min: skaner → odprawa (gdy pora) → eksport `latest.json` |
| `scanner.py` | nowe newsy + ruchy cen → alert (co się wydarzyło / dlaczego ważne / wartość czy nastroje) |
| `briefing.py` | odprawy 08:00, 13:00, 15:15, 16:00, 22:15 czasu PL |
| `news.py` | RSS (Google News, MarketWatch, CNBC, Fed) |
| `market.py` | notowania (Yahoo Finance, opóźnione), FRED (stopy, CPI, PPI, praca, PKB, M2, bilans Fed) |
| `sec.py` | SEC EDGAR: weryfikacja tożsamości (CIK, nazwa prawna, giełda) i dokumenty |
| `fundamentals.py` | dane finansowe + reverse DCF |
| `calendar_events.py` | FOMC, BLS, wyniki spółek + wyjaśnienia wydarzeń |
| `watchlist.json` | obserwowane spółki i Twoje progi cenowe alertów |
| `radar/` | RADAR wypowiedzi: `collect` (źródła, deduplikacja, weryfikacja cytatów), `analyze` (13 punktów), `credibility` (rejestr obietnic, Form 4 / 10b5-1), `reaction` (5 min – 1 tydzień vs sektor i SPY), `valuation` (propozycje), `relations` (mapa powiązań z SEC), `events` (przypomnienia i analiza po wydarzeniu), `run` (cykl i eksport `radar.json`) |
| `daemon.py` | tryb lokalny: pętla całą dobę, `.env`, wykrywanie przerw |
| `charlie.py`, `telegram_bot.py` | pytania i screenshoty przez Telegram (tylko od właściciela) |
| `plan.py` | poziomy kupna użytkownika (`/kup`, `/plan`, `/usun`) i alerty spadku od szczytu |
| `llm.py` | wspólne wywołanie Claude API ze strukturalną odpowiedzią JSON |
| `events.json` | Twoje wydarzenia do przypomnień |
| `config.py` | zapytania, tickery, serie FRED, godziny odpraw |

Starsze tryby (`--mode premarket|intraday|close|scan`) nadal działają; harmonogram używa `--mode cycle`.
