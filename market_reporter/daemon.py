"""Tryb lokalny: agent działa w pętli na Twoim komputerze i wysyła alerty.

    python -m market_reporter --mode daemon [--interval 10] [--serve 8765]

Działa tylko wtedy, gdy komputer jest włączony, nie śpi i ma internet.
"""
from __future__ import annotations

import functools
import http.server
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config, report

log = logging.getLogger(__name__)
FAILS_BEFORE_ALERT = 3


def load_env(path: Path) -> int:
    """Wczytuje KLUCZ=wartość z pliku .env (nie nadpisuje zmiennych już ustawionych)."""
    n = 0
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return 0
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v
            n += 1
    return n


def gap_note(last_iso: str | None, now: datetime, interval_min: int) -> str | None:
    """Jeśli od ostatniego cyklu minęło dużo więcej niż interwał, komputer spał lub był wyłączony."""
    if not last_iso:
        return None
    try:
        gap = now - datetime.fromisoformat(last_iso)
    except ValueError:
        return None
    if gap < timedelta(minutes=max(3 * interval_min, 45)):
        return None
    h = gap.total_seconds() / 3600
    return (f"⚠️ Przerwa w monitoringu: {h:.1f} h (od {datetime.fromisoformat(last_iso).astimezone(config.PL_TZ):%d.%m %H:%M} "
            f"do {now.astimezone(config.PL_TZ):%d.%m %H:%M}). Komputer był wyłączony, uśpiony albo bez internetu. "
            "Wydarzeń z tego czasu mogłem nie zauważyć.")


def cached_state(path: Path):
    """Zwraca funkcję czytającą stan z dysku tylko wtedy, gdy plik się zmienił (dla odczytów co sekundę)."""
    box: dict = {"mtime": None, "state": {}}

    def get() -> dict:
        try:
            m = path.stat().st_mtime
        except OSError:
            return box["state"]
        if m != box["mtime"]:
            box["mtime"], box["state"] = m, report.load_state(path)
        return box["state"]
    return get


def serve(directory: Path, port: int) -> None:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    handler.log_message = lambda *a, **k: None  # type: ignore[method-assign]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log.info("Panel lokalny: http://localhost:%d/", port)


def loop(run_cycle, deliver, state_path: Path, interval_min: int, max_cycles: int | None = None,
         sleep=time.sleep, clock=lambda: datetime.now(timezone.utc), on_start=None) -> int:
    """run_cycle(now, state) -> state. Błąd jednego cyklu nie zatrzymuje agenta."""
    state = report.load_state(state_path)
    if on_start:
        on_start(lambda: report.load_state(state_path))  # np. nasłuch pytań; czyta ostatni zapisany stan
    now = clock()
    note = gap_note(state.get("daemon_last_cycle"), now, interval_min)
    start = (f"✅ Rational Investor: agent wystartował {now.astimezone(config.PL_TZ):%d.%m %H:%M}. "
             f"Skanuję co {interval_min} min, całą dobę, dopóki komputer jest włączony i ma internet.")
    deliver("Agent wystartował", start + (f"\n\n{note}" if note else ""))
    fails, n = 0, 0
    while max_cycles is None or n < max_cycles:
        n += 1
        now = clock()
        if n > 1:
            note = gap_note(state.get("daemon_last_cycle"), now, interval_min)
            if note:
                deliver("Przerwa w monitoringu", note)
        try:
            state = run_cycle(now, state)
            if fails >= FAILS_BEFORE_ALERT:
                deliver("Agent znów działa", "✅ Agent znów działa po serii błędów.")
            fails = 0
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            fails += 1
            log.exception("Cykl nieudany (%d z rzędu): %s", fails, exc)
            if fails == FAILS_BEFORE_ALERT:
                deliver("Agent ma problem", f"⚠️ {fails} nieudane cykle z rzędu. Ostatni błąd: {str(exc)[:300]}. "
                                            "Sprawdź internet i okno z programem. Próbuję dalej.")
        state["daemon_last_cycle"] = clock().isoformat()
        report.save_state(state_path, state)
        if max_cycles is None or n < max_cycles:
            sleep(max(30, interval_min * 60 - (clock() - now).total_seconds()))
    return 0
