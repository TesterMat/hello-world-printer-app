"""Wspólne wywołanie Claude z ustrukturyzowaną odpowiedzią (JSON wg schematu)."""
from __future__ import annotations

import json
import logging
import os

from . import config

log = logging.getLogger(__name__)


def available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))


def _call(system: str, content, output_config: dict):
    """Jedno wywołanie; zwraca tekst odpowiedzi albo None (brak klucza, błąd API, odmowa)."""
    if not available():
        return None
    import anthropic

    client = anthropic.Anthropic()
    try:
        resp = client.beta.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=16000,
            system=system,
            output_config=output_config,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": content}],
        )
    except anthropic.APIConnectionError as exc:
        log.warning("Claude: brak połączenia: %s", exc)
        return None
    except anthropic.RateLimitError as exc:
        log.warning("Claude: limit zapytań: %s", exc)
        return None
    except anthropic.APIStatusError as exc:
        log.warning("Claude: błąd API (%s): %s", exc.status_code, exc.message)
        return None
    if resp.stop_reason != "end_turn":
        log.warning("Claude: stop_reason=%s", resp.stop_reason)
        return None
    return next((b.text for b in resp.content if b.type == "text"), None)


def text(system: str, content, effort: str = "medium") -> str | None:
    """Odpowiedź tekstowa; content może być tekstem albo listą bloków (np. obraz + tekst)."""
    return _call(system, content, {"effort": effort})


def structured(system: str, content: str, schema: dict, effort: str = "medium") -> dict | None:
    """Zwraca dict zgodny ze schematem albo None (brak klucza, błąd API, odmowa)."""
    raw = _call(system, content, {"effort": effort, "format": {"type": "json_schema", "schema": schema}})
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        log.warning("Claude: niepoprawny JSON")
        return None
