"""Lokalne API panelu (tylko 127.0.0.1): dane śróddzienne i pytania do Charliego.

Klucze zostają po stronie agenta - przeglądarka dostaje tylko wyniki.
"""
from __future__ import annotations

import http.server
import json
import logging
import time
import urllib.parse

from . import charlie, config, outbox, volatility, webpush, whatsapp, world

log = logging.getLogger(__name__)
# interwał -> (interwał Yahoo, okres); Yahoo udostępnia dane minutowe tylko z ostatnich dni
INTRADAY = {"1m": ("1m", "5d"), "5m": ("5m", "1mo"), "15m": ("15m", "1mo"), "30m": ("30m", "1mo"), "1h": ("60m", "6mo")}
CACHE_SECONDS = 60
_cache: dict = {}
WEBHOOK = "/api/whatsapp/webhook"
AI_PER_HOUR = 30   # limit pytań do AI z panelu - ochrona przed przypadkowym kosztem
_ai_calls: list[float] = []


def ai_allowed(now=time.time) -> bool:
    t = now()
    _ai_calls[:] = [x for x in _ai_calls if t - x < 3600]
    if len(_ai_calls) >= AI_PER_HOUR:
        return False
    _ai_calls.append(t)
    return True


def known_tickers() -> set[str]:
    return {t for g in config.TICKERS.values() for t in g} | world.tickers()


def fetch_bars(ticker: str, interval: str, prepost: bool = False) -> list[list]:
    import yfinance as yf

    yf_interval, period = INTRADAY[interval]
    h = yf.Ticker(ticker).history(period=period, interval=yf_interval, auto_adjust=False, prepost=prepost)
    return [[int(i.timestamp()), round(float(r["Open"]), 4), round(float(r["High"]), 4), round(float(r["Low"]), 4),
             round(float(r["Close"]), 4), int(r["Volume"]) if r["Volume"] == r["Volume"] else 0]
            for i, r in h.iterrows() if r["Close"] == r["Close"]]


def bars(ticker: str, interval: str, fetcher=fetch_bars, now=time.time) -> tuple[int, dict]:
    if interval not in INTRADAY:
        return 400, {"error": "Nieobsługiwany interwał."}
    if ticker not in known_tickers():
        return 404, {"error": "Nieznany symbol."}
    key = (ticker, interval)
    hit = _cache.get(key)
    if hit and now() - hit[0] < CACHE_SECONDS:
        return 200, hit[1]
    try:
        candles = fetcher(ticker, interval)
    except Exception as exc:
        log.warning("Dane śróddzienne %s %s: %s", ticker, interval, exc)
        return 502, {"error": "Brak zweryfikowanych danych: dostawca nie odpowiedział."}
    doc = {"ticker": ticker, "interval": interval, "currency": world.currency(ticker),
           "source": "Yahoo Finance (dane opóźnione)", "candles": candles}
    _cache[key] = (now(), doc)
    return 200, doc


def intraday(ticker: str, fetcher=fetch_bars, now=time.time) -> tuple[int, dict]:
    """Zachowanie w porach dnia z ostatniego miesiąca (świece 15-minutowe). Tylko rynek USA."""
    if ticker not in known_tickers():
        return 404, {"error": "Nieznany symbol."}
    if "." in ticker or ticker.startswith("^"):
        return 400, {"error": "Analiza pór dnia działa na razie tylko dla spółek notowanych w USA."}
    hit = _cache.get((ticker, "pory"))
    if hit and now() - hit[0] < 3600:
        return 200, hit[1]
    try:
        doc = {"ticker": ticker, "source": "Yahoo Finance, świece 15-minutowe z ostatniego miesiąca (opóźnione)",
               **volatility.intraday(fetcher(ticker, "15m", True))}
    except Exception as exc:
        log.warning("Pory dnia %s: %s", ticker, exc)
        return 502, {"error": "Brak zweryfikowanych danych: dostawca nie odpowiedział."}
    _cache[(ticker, "pory")] = (now(), doc)
    return 200, doc


def handler(directory: str, get_state):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=directory, **k)

        def log_message(self, *a, **k):  # bez logu każdego żądania
            pass

        def _json(self, code: int, doc: dict) -> None:
            body = json.dumps(doc, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _tunnelled(self) -> bool:
            """Żądanie przyszło z internetu przez tunel (np. dla webhooka WhatsApp), a nie z tego komputera."""
            return any(self.headers.get(h) for h in ("X-Forwarded-For", "CF-Connecting-IP", "X-Real-IP", "Forwarded"))

        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path == WEBHOOK:
                q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
                challenge = whatsapp.verify(q)
                if challenge is None:
                    return self._json(403, {"error": "Zły token weryfikacyjny."})
                body = challenge.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                return self.wfile.write(body)
            if self._tunnelled():
                return self._json(403, {"error": "Z internetu dostępny jest tylko webhook."})
            if url.path == "/api/push/key":
                return self._json(200, {"key": webpush.public_key() if webpush.configured() else None})
            if url.path == "/api/bars":
                q = urllib.parse.parse_qs(url.query)
                return self._json(*bars(q.get("t", [""])[0], q.get("i", [""])[0]))
            if url.path == "/api/intraday":
                return self._json(*intraday(urllib.parse.parse_qs(url.query).get("t", [""])[0]))
            if url.path == "/api/ping":
                return self._json(200, {"ok": True})
            return super().do_GET()

        def do_POST(self):
            if urllib.parse.urlparse(self.path).path == WEBHOOK:
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(min(n, 200000))
                if not whatsapp.signature_ok(raw, self.headers.get("X-Hub-Signature-256")):
                    return self._json(403, {"error": "Zły podpis."})
                try:
                    updates = whatsapp.statuses(json.loads(raw.decode("utf-8")))
                except (ValueError, UnicodeDecodeError):
                    return self._json(400, {"error": "Niepoprawne żądanie."})
                box = outbox.default()
                for s in updates if box else []:
                    box.apply_status(s["id"], s["status"], s["error"])
                return self._json(200, {"ok": True})
            if self._tunnelled():
                return self._json(403, {"error": "Z internetu dostępny jest tylko webhook."})
            if self.headers.get("Origin") and urllib.parse.urlparse(self.headers["Origin"]).hostname not in ("localhost", "127.0.0.1"):
                return self._json(403, {"error": "Tylko z panelu lokalnego."})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                req = json.loads(self.rfile.read(min(n, 20000)).decode("utf-8")) if n else {}
            except (ValueError, UnicodeDecodeError):
                return self._json(400, {"error": "Niepoprawne żądanie."})
            path = urllib.parse.urlparse(self.path).path
            if path in ("/api/explain", "/api/ask") and not ai_allowed():
                return self._json(429, {"error": f"Limit {AI_PER_HOUR} pytań do AI na godzinę został wykorzystany. Spróbuj później."})
            try:
                if path == "/api/explain":
                    t, d1, d2 = str(req.get("ticker", "")), str(req.get("from", ""))[:10], str(req.get("to", ""))[:10]
                    if t not in known_tickers() or not d1 or not d2:
                        return self._json(400, {"error": "Podaj spółkę i okres."})
                    state = get_state()
                    return self._json(200, {"text": charlie.explain_range(t, d1, d2, req.get("stats") or {}, state),
                                            "events": charlie.range_events(t, d1, d2, state)})
                if path == "/api/push/subscribe":
                    if not webpush.configured():
                        return self._json(400, {"error": "Brak kluczy VAPID w .env - instrukcja w LOKALNIE.md."})
                    return self._json(200, {"ok": True}) if webpush.subscribe(req) else self._json(400, {"error": "Niepoprawna subskrypcja."})
                if path == "/api/ask":
                    q = str(req.get("question", "")).strip()[:2000]
                    if not q:
                        return self._json(400, {"error": "Wpisz pytanie."})
                    return self._json(200, {"text": charlie.answer(q, get_state())})
            except Exception as exc:
                log.exception("API %s: %s", path, exc)
                return self._json(500, {"error": "Błąd po stronie agenta - szczegóły w oknie programu."})
            return self._json(404, {"error": "Nie ma takiego adresu."})
    return Handler
