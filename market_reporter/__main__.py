"""Uruchomienie: python -m market_reporter [--mode auto|premarket|intraday|close] [--dry-run]

Tryb auto wybiera raport wg czasu w Nowym Jorku (dni robocze):
  8:00-8:59  -> premarket (przed otwarciem 9:30)
  9:00-15:59 -> intraday  (co godzinę w trakcie sesji)
  16:00-16:59 -> close    (po zamknięciu)
  inaczej    -> pomiń
"""
from __future__ import annotations

import argparse
import html
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import (analysis, config, cycle, daemon, live, market, news, notify, outbox, quiet, report, scanner, telegram_bot,
               webpush, whatsapp)

log = logging.getLogger("market_reporter")
DEFAULT_DATA = "site_data/data/latest.json"


def auto_mode(now: datetime) -> str | None:
    ny = now.astimezone(config.NY_TZ)
    if ny.weekday() >= 5:
        return None
    if ny.hour == 8:
        return "premarket"
    if 9 <= ny.hour <= 15:
        return "intraday"
    if ny.hour == 16:
        return "close"
    return None


def deliver(subject: str, text: str, html_body: str | None = None) -> bool:
    sent = False
    for fn, a in ((notify.send_email, (subject, text, html_body or f"<pre>{html.escape(text)}</pre>")),
                  (notify.send_telegram, (text,))):
        try:
            sent |= fn(*a)
        except Exception as exc:
            log.error("Wysyłka %s nieudana: %s", fn.__name__, exc)
    return sent


def message(item: dict) -> str:
    """Treść dla Telegrama i e-maila: priorytet, tekst i link do panelu."""
    head = f"{outbox.ICON[item['priority']]} {item['priority']}\n" if item["priority"] != outbox.INFO else ""
    return head + item["text"] + (f"\n\n🔗 {item['link']}" if item.get("link") else "")


def make_outbox(state_dir: Path, dry_run: bool) -> outbox.Outbox:
    def telegram(item):
        notify.send_telegram(message(item))

    def email(item):
        text = message(item)
        notify.send_email(item["subject"], text, f"<pre>{html.escape(text)}</pre>")

    senders = {} if dry_run else {
        "telegram": (lambda: bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID")), telegram),
        "email": (lambda: bool(os.environ.get("SMTP_HOST") and os.environ.get("REPORT_EMAIL_TO")), email),
        "whatsapp": (whatsapp.enabled, whatsapp.send),
        "webpush": (webpush.enabled, webpush.send),
    }
    box = outbox.Outbox(state_dir / "outbox.json", senders,
                        fallback=lambda s, t: print(f"\n=== {s} ===\n{t}\n", flush=True))
    outbox.set_default(box)
    return box


def run_scan_mode(now: datetime, args) -> int:
    if not args.force and not scanner.scan_window(now):
        log.info("Poza oknem skanowania - koniec.")
        return 0
    state_path = Path(args.state).with_name("scan_state.json")
    state = report.load_state(state_path)
    alert, new_state = scanner.run_scan(now, news.fetch_all(now), market.fetch_quotes(), state)
    if alert:
        print(alert)
        if not args.dry_run:
            subject = "ALERT: " + alert.splitlines()[1][:80] if len(alert.splitlines()) > 1 else "ALERT rynkowy"
            deliver(subject, alert)
    else:
        log.info("Brak istotnych zmian - bez alertu.")
    report.save_state(state_path, new_state)
    return 0


def run_cycle_mode(now: datetime, args) -> int:
    state_path = Path(args.state).with_name("cycle_state.json")
    state = report.load_state(state_path)

    box = make_outbox(state_path.parent, args.dry_run)

    def send(subject: str, text: str, **kw) -> None:
        box.submit(subject, text, **kw)

    state = cycle.run(now, state, send, Path(args.data), force_slot=args.briefing, force_scan=args.force)
    report.save_state(state_path, state)
    return 0


def run_daemon_mode(args) -> int:
    root = Path(__file__).resolve().parent.parent
    loaded = daemon.load_env(root / ".env")
    logging.getLogger("market_reporter").info("Wczytano %d ustawień z .env", loaded)
    os.environ.setdefault("SCAN_ALWAYS", "1")  # lokalnie skanujemy całą dobę, także w weekendy
    site = root / "web" / "out"
    data = Path(args.data) if args.data != DEFAULT_DATA else (site / "data" / "latest.json" if site.is_dir() else Path(DEFAULT_DATA))
    if args.serve and site.is_dir():
        daemon.serve(site, args.serve, daemon.cached_state(Path(args.state).with_name("cycle_state.json")))
    box = make_outbox(Path(args.state).parent, args.dry_run)
    channels = [n for n, (on, _) in box.senders.items() if on()]
    if channels:
        log.info("Kanały powiadomień: %s", ", ".join(channels))
    elif not args.dry_run:
        log.warning("Brak kanału powiadomień w .env (Telegram, WhatsApp, e-mail, Web Push) - alerty będą tylko w tym oknie.")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        log.warning("Brak ANTHROPIC_API_KEY - agent zbiera dane, ale bez analizy AI nie oceni wiadomości.")

    def send_now(subject: str, text: str, **kw) -> None:
        box.submit(subject, text, **kw)

    send = quiet.wrap(send_now, Path(args.state).with_name("held_alerts.json"), lambda: datetime.now(timezone.utc))

    def one(now: datetime, state: dict) -> dict:
        return cycle.run(now, state, send, data, force_scan=args.force)

    def on_start(get_state) -> None:
        if not args.dry_run:
            telegram_bot.start(get_state)
        if live.enabled():
            live.start(data.with_name("live.json"), daemon.cached_state(Path(args.state).with_name("cycle_state.json")), send)
        else:
            log.info("Ceny na żywo wyłączone (potrzebne klucze Alpaca w .env) - notowania odświeżam co %d min.", args.interval)

    try:
        return daemon.loop(one, send, Path(args.state).with_name("cycle_state.json"), args.interval, args.max_cycles,
                           on_start=on_start)
    except KeyboardInterrupt:
        log.info("Zatrzymano.")
        return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Raporty: Anthropic + rynek USA + stopy")
    p.add_argument("--mode", default="auto", choices=["auto", "premarket", "intraday", "close", "scan", "cycle", "daemon"])
    p.add_argument("--interval", type=int, default=10, help="tryb daemon: co ile minut skanować")
    p.add_argument("--serve", type=int, default=0, help="tryb daemon: port lokalnego panelu (np. 8765)")
    p.add_argument("--max-cycles", type=int, default=None, help=argparse.SUPPRESS)
    p.add_argument("--dry-run", action="store_true", help="nie wysyłaj, tylko wypisz/zapisz")
    p.add_argument("--state", default="state/last_snapshot.json")
    p.add_argument("--out-dir", default="reports")
    p.add_argument("--force", action="store_true", help="skanuj także poza oknem czasowym")
    p.add_argument("--data", default=DEFAULT_DATA, help="plik JSON dla aplikacji webowej")
    p.add_argument("--briefing", choices=[k for _, k, _ in config.BRIEFING_SLOTS],
                   help="wymuś odprawę danego typu teraz (tryb cycle)")
    args = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # konsola Windows nie zna emoji - nie przerywaj z tego powodu
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.mode == "daemon":
        return run_daemon_mode(args)
    now = datetime.now(timezone.utc)
    if args.mode == "cycle":
        return run_cycle_mode(now, args)
    if args.mode == "scan":
        return run_scan_mode(now, args)
    mode = auto_mode(now) if args.mode == "auto" else args.mode
    if not mode:
        log.info("Poza godzinami raportów (%s NY) - koniec.", now.astimezone(config.NY_TZ).strftime("%a %H:%M"))
        return 0

    state_path = Path(args.state)
    prev = report.load_state(state_path)
    log.info("Tryb: %s. Pobieram dane...", mode)
    news_items = news.fetch_all(now)
    quotes = market.fetch_quotes()
    rates = market.fetch_rates()
    today = now.astimezone(config.NY_TZ).date().isoformat()
    changes = report.compute_changes(mode, quotes, news_items, prev, today)
    if mode == "close" and prev.get("day") == today:
        # na zamknięcie pokaż ruch od pierwszego raportu dnia
        start = prev.get("day_start_quotes", {})
        changes["moves_since_last"] = {t: (q["price"] / start[t] - 1) * 100
                                       for t, q in quotes.items() if start.get(t)}

    ai_text = analysis.analyze(mode, quotes, rates, changes)
    text = report.render_text(mode, now, quotes, rates, changes, ai_text)
    html_body = report.render_html(mode, now, quotes, rates, changes, ai_text)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = now.astimezone(config.NY_TZ).strftime("%Y%m%d-%H%M")
    (out_dir / f"{stamp}-{mode}.html").write_text(html_body, encoding="utf-8")
    (out_dir / f"{stamp}-{mode}.txt").write_text(text, encoding="utf-8")

    if args.dry_run:
        print(text)
    else:
        subject = f"{report.MODE_TITLES[mode]} - {now.astimezone(config.NY_TZ):%d.%m %H:%M} NY"
        if not deliver(subject, text, html_body):
            log.warning("Nic nie wysłano (brak konfiguracji SMTP/Telegram). Raport zapisany w %s", out_dir)
            print(text)

    report.save_state(state_path, report.build_snapshot(now, mode, quotes, rates, news_items, prev))
    return 0


if __name__ == "__main__":
    sys.exit(main())
