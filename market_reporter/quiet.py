"""Godziny ciszy: w nocy zwykłe alerty czekają i rano przychodzą jako jedno zestawienie.

Ustawienie w .env: QUIET_HOURS=23-7 (czas polski). Alerty pilne (Twój poziom kupna, problem agenta)
i wszystkie o priorytecie KRYTYCZNE
przechodzą od razu. Wstrzymane alerty są zapisane w pliku, więc nie giną przy restarcie.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

from . import config

URGENT = ("Poziom kupna", "Agent ma problem", "Agent wystartował", "Agent znów działa")
MAX_HELD = 40
_lock = threading.Lock()


def window() -> tuple[int, int] | None:
    raw = os.environ.get("QUIET_HOURS", "").strip()
    try:
        a, b = (int(x) for x in raw.split("-"))
    except ValueError:
        return None
    return (a, b) if 0 <= a <= 23 and 0 <= b <= 23 and a != b else None


def is_quiet(now: datetime) -> bool:
    w = window()
    if not w:
        return False
    h = now.astimezone(config.PL_TZ).hour
    return w[0] <= h < w[1] if w[0] < w[1] else h >= w[0] or h < w[1]


def _load(path: Path) -> list[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _save(path: Path, items: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def wrap(send, path: Path, clock):
    """Zwraca funkcję wysyłającą, która respektuje godziny ciszy."""
    def deliver(subject: str, text: str, **kw) -> None:
        now = clock()
        with _lock:
            held = _load(path)
            if is_quiet(now) and not subject.startswith(URGENT) and kw.get("priority") != "KRYTYCZNE":
                if not any(h["subject"] == subject and h["text"] == text for h in held):  # bez powtórek
                    held.append({"time": now.isoformat(), "subject": subject, "text": text})
                    _save(path, held[-MAX_HELD:])
                return
            if held and not is_quiet(now):
                _save(path, [])
                body = "\n\n———\n\n".join(f"{datetime.fromisoformat(h['time']).astimezone(config.PL_TZ):%H:%M} · {h['subject']}\n{h['text']}"
                                          for h in held)
                send(f"Z nocy: {len(held)} wstrzymanych alertów", f"🌙 Alerty wstrzymane w godzinach ciszy ({len(held)}):\n\n{body}")
        send(subject, text, **kw)
    return deliver
