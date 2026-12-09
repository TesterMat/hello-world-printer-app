"""Budowa raportu: porównanie z poprzednim stanem i renderowanie (tekst/HTML)."""
from __future__ import annotations

import html
import json
import os
from datetime import datetime
from pathlib import Path

from . import config

MODE_TITLES = {
    "premarket": "Raport przed otwarciem sesji",
    "intraday": "Aktualizacja w trakcie sesji",
    "close": "Podsumowanie po zamknięciu sesji",
}


# ---------------------------------------------------------------- stan
def load_state(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save_state(path: Path, snapshot: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")  # zapis atomowy: nagłe wyłączenie komputera nie uszkodzi stanu
    tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def build_snapshot(now: datetime, mode: str, quotes: dict, rates: dict, news: dict, prev: dict) -> dict:
    """Snapshot do zapisania; pamięta też ceny z otwarcia dnia (do raportu na zamknięcie)."""
    today = now.astimezone(config.NY_TZ).date().isoformat()
    seen = set(prev.get("seen_news", [])) if prev.get("day") == today else set()
    seen |= {i.key for items in news.values() for i in items}
    same_day = prev.get("day") == today
    day_start = prev.get("day_start_quotes") if same_day else None
    # brakujące (np. chwilowy błąd pobierania) notowania bierzemy z poprzedniego stanu
    current = {**(prev.get("quotes", {}) if same_day else {}),
               **{t: q["price"] for t, q in quotes.items()}}
    return {
        "time": now.isoformat(),
        "day": today,
        "mode": mode,
        "quotes": current,
        "day_start_quotes": day_start or current,
        "rates": {s: r["value"] for s, r in rates.items()},
        "seen_news": sorted(seen),
    }


def compute_changes(mode: str, quotes: dict, news: dict, prev: dict, today: str) -> dict:
    """Co się zmieniło od ostatniego raportu: ruchy cen i nowe nagłówki."""
    same_day = prev.get("day") == today
    prev_q = prev.get("quotes", {}) if same_day else {}
    seen = set(prev.get("seen_news", [])) if same_day else set()
    moves = {}
    for t, q in quotes.items():
        p = prev_q.get(t)
        if p:
            moves[t] = (q["price"] / p - 1) * 100
    new_news = {s: [i for i in items if i.key not in seen] for s, items in news.items()}
    if mode == "premarket" or not same_day:
        new_news = news  # przed otwarciem: pełny przegląd ostatnich 24h
    return {"since": prev.get("time") if same_day else None,
            "moves_since_last": moves, "new_news": new_news}


# ---------------------------------------------------------------- format
def _fmt_num(v: float | None, digits: int = 2) -> str:
    return "—" if v is None else f"{v:,.{digits}f}".replace(",", " ")


def _fmt_pct(v: float | None) -> str:
    if v is None:
        return "—"
    arrow = "▲" if v > 0 else ("▼" if v < 0 else "•")
    return f"{arrow} {v:+.2f}%"


def market_rows(quotes: dict, moves: dict):
    for group in config.TICKERS:
        rows = [(t, q) for t, q in quotes.items() if q["group"] == group]
        if rows:
            yield group, [(q["name"], q["price"], q["change_pct"], moves.get(t)) for t, q in rows]


def top_movers(quotes: dict, n: int = 3) -> list[str]:
    stocks = [(q["name"], q["change_pct"]) for q in quotes.values()
              if q["change_pct"] is not None and q["group"] == "Anthropic i ekosystem"]
    stocks.sort(key=lambda x: abs(x[1]), reverse=True)
    return [f"{n_} {_fmt_pct(c)}" for n_, c in stocks[:n]]


def render_text(mode: str, now: datetime, quotes: dict, rates: dict, changes: dict, analysis: str | None) -> str:
    ny = now.astimezone(config.NY_TZ)
    lines = [f"📊 {MODE_TITLES[mode]}", f"{ny:%Y-%m-%d %H:%M} (Nowy Jork)", ""]
    if analysis:
        lines += ["🧠 ANALIZA", analysis.strip(), ""]
    lines.append("📈 RYNKI (zmiana d/d | od ostatniego raportu)")
    for group, rows in market_rows(quotes, changes["moves_since_last"]):
        lines.append(f"— {group}")
        for name, price, chg, mv in rows:
            extra = f" | {_fmt_pct(mv)}" if mv is not None else ""
            lines.append(f"  {name}: {_fmt_num(price)} {_fmt_pct(chg)}{extra}")
    if rates:
        lines += ["", "🏦 STOPY PROCENTOWE (FRED)"]
        for r in rates.values():
            d = f" (zm. {r['value'] - r['prev']:+.2f})" if r["prev"] is not None else ""
            lines.append(f"  {r['name']}: {r['value']:.2f}{d} [{r['date']}]")
    label = "NAJWAŻNIEJSZE NEWSY (24h)" if mode == "premarket" else "NOWE NEWSY od ostatniego raportu"
    lines += ["", f"📰 {label}"]
    any_news = False
    for section, items in changes["new_news"].items():
        if not items:
            continue
        any_news = True
        lines.append(f"— {section} ({len(items)})")
        for i in items[:8]:
            lines.append(f"  • {i.title} [{i.source}]")
            lines.append(f"    {i.link}")
    if not any_news:
        lines.append("  Brak nowych wiadomości.")
    lines += ["", "ℹ️ Materiał informacyjny, nie stanowi rekomendacji inwestycyjnej."]
    return "\n".join(lines)


def render_html(mode: str, now: datetime, quotes: dict, rates: dict, changes: dict, analysis: str | None) -> str:
    e = html.escape
    ny = now.astimezone(config.NY_TZ)

    def color(v):
        return "#666" if v is None else ("#0a7d32" if v > 0 else ("#c62828" if v < 0 else "#666"))

    parts = [
        "<html><body style='font-family:Arial,sans-serif;max-width:760px;color:#222'>",
        f"<h2 style='margin-bottom:0'>{e(MODE_TITLES[mode])}</h2>",
        f"<div style='color:#666'>{ny:%Y-%m-%d %H:%M} czasu nowojorskiego</div>",
    ]
    if analysis:
        body = "<br>".join(e(line) for line in analysis.strip().splitlines())
        parts.append("<h3>🧠 Analiza</h3>"
                     f"<div style='background:#f5f7fa;padding:12px;border-radius:6px'>{body}</div>")
    parts.append("<h3>📈 Rynki</h3><table style='border-collapse:collapse;width:100%;font-size:14px'>"
                 "<tr style='background:#eee'><th align=left>Instrument</th><th align=right>Kurs</th>"
                 "<th align=right>d/d</th><th align=right>od ost. raportu</th></tr>")
    for group, rows in market_rows(quotes, changes["moves_since_last"]):
        parts.append(f"<tr><td colspan=4 style='padding-top:8px'><b>{e(group)}</b></td></tr>")
        for name, price, chg, mv in rows:
            parts.append(
                f"<tr><td>{e(name)}</td><td align=right>{_fmt_num(price)}</td>"
                f"<td align=right style='color:{color(chg)}'>{_fmt_pct(chg)}</td>"
                f"<td align=right style='color:{color(mv)}'>{_fmt_pct(mv)}</td></tr>")
    parts.append("</table>")
    if rates:
        parts.append("<h3>🏦 Stopy procentowe (FRED)</h3><ul>")
        for r in rates.values():
            d = f" (zm. {r['value'] - r['prev']:+.2f})" if r["prev"] is not None else ""
            parts.append(f"<li>{e(r['name'])}: <b>{r['value']:.2f}</b>{d} <small>[{e(r['date'])}]</small></li>")
        parts.append("</ul>")
    label = "Najważniejsze newsy (24h)" if mode == "premarket" else "Nowe newsy od ostatniego raportu"
    parts.append(f"<h3>📰 {label}</h3>")
    for section, items in changes["new_news"].items():
        if not items:
            continue
        parts.append(f"<h4 style='margin-bottom:4px'>{e(section)} ({len(items)})</h4><ul>")
        for i in items:
            parts.append(f"<li><a href='{e(i.link)}'>{e(i.title)}</a> <small style='color:#666'>{e(i.source)}</small></li>")
        parts.append("</ul>")
    parts.append("<p style='color:#999;font-size:12px'>Materiał informacyjny, nie stanowi rekomendacji inwestycyjnej.</p>")
    parts.append("</body></html>")
    return "\n".join(parts)
