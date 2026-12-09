"""Wysyłka raportu: e-mail (SMTP) i/lub Telegram. Konfiguracja przez zmienne środowiskowe."""
from __future__ import annotations

import json
import logging
import os
import smtplib
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

log = logging.getLogger(__name__)
TELEGRAM_LIMIT = 4000


def send_email(subject: str, text: str, html_body: str) -> bool:
    host, to = os.environ.get("SMTP_HOST"), os.environ.get("REPORT_EMAIL_TO")
    if not (host and to):
        return False
    user = os.environ.get("SMTP_USER", "")
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = os.environ.get("REPORT_EMAIL_FROM", user)
    msg["To"] = to
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    port = int(os.environ.get("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=30) as s:
        s.starttls()
        if user:
            s.login(user, os.environ.get("SMTP_PASSWORD", ""))
        s.sendmail(msg["From"], [a.strip() for a in to.split(",")], msg.as_string())
    log.info("Wysłano e-mail do %s", to)
    return True


def chunk(text: str, limit: int = TELEGRAM_LIMIT) -> list[str]:
    parts, cur = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            parts.append(line[:limit])
            line = line[limit:]
        if len(cur) + len(line) > limit:
            parts.append(cur)
            cur = ""
        cur += line
    if cur:
        parts.append(cur)
    return parts


def send_telegram(text: str) -> bool:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for part in chunk(text):
        body = json.dumps({"chat_id": chat, "text": part, "disable_web_page_preview": True}).encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()
    log.info("Wysłano wiadomość Telegram")
    return True
