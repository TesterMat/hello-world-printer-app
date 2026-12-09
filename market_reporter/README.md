# market_reporter — backend agenta Rational Investor

Opis całości, uruchomienie i koszty: [../RATIONAL_INVESTOR.md](../RATIONAL_INVESTOR.md).

| Plik | Rola |
|---|---|
| `cycle.py` | jeden cykl co 15 min: skaner → odprawa (gdy pora) → eksport `latest.json` |
| `scanner.py` | nowe newsy + ruchy cen → alert (co się wydarzyło / dlaczego ważne / wartość czy nastroje) |
| `briefing.py` | odprawy 08:00, 13:00, 15:15, 16:00, 22:15 czasu PL |
| `news.py` | RSS (Google News, MarketWatch, CNBC, Fed) + radar wypowiedzi |
| `market.py` | notowania (Yahoo Finance, opóźnione), FRED (stopy, CPI, PPI, praca, PKB, M2, bilans Fed) |
| `sec.py` | SEC EDGAR: weryfikacja tożsamości (CIK, nazwa prawna, giełda) i dokumenty |
| `fundamentals.py` | dane finansowe + reverse DCF |
| `calendar_events.py` | FOMC, BLS, wyniki spółek + wyjaśnienia wydarzeń |
| `watchlist.json` | obserwowane spółki i Twoje progi cenowe alertów |
| `config.py` | zapytania, tickery, serie FRED, godziny odpraw |

Starsze tryby (`--mode premarket|intraday|close|scan`) nadal działają; harmonogram używa `--mode cycle`.
