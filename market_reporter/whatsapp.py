"""WhatsApp: oficjalne WhatsApp Business Platform Cloud API (Meta). Bez automatyzacji WhatsApp Web.

Wiadomości inicjowane przez agenta muszą iść przez zatwierdzony szablon (kategoria "utility"),
bo zwykły tekst wolno wysyłać tylko w ciągu 24 h od ostatniej wiadomości odbiorcy.
Szablon do założenia w WhatsApp Manager (nazwa domyślna ri_alert, język pl), treść:

    Rational Investor - {{1}}
    {{2}}
    Szczegóły: {{3}}
    To informacja, nie rekomendacja inwestycyjna.

Dostarczenie potwierdza wyłącznie webhook Meta - sama odpowiedź API oznacza tylko przyjęcie do wysyłki.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.request

HEAD_MAX, BODY_MAX = 60, 700   # całość treści szablonu z parametrami musi zmieścić się w 1024 znakach
STATUS_PL = {"sent": "wysłana", "delivered": "dostarczona", "read": "przeczytana", "failed": "nieudana"}


def enabled() -> bool:
    return all(os.environ.get(k) for k in ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_ID", "WHATSAPP_TO"))


def compact(text: str, limit: int) -> str:
    """Parametr szablonu nie może mieć nowych linii, tabulatorów ani wielu spacji z rzędu."""
    flat = " • ".join(ln.strip() for ln in text.splitlines() if ln.strip())
    flat = re.sub(r"\s{2,}", " ", flat.replace("\t", " "))
    return flat if len(flat) <= limit else flat[:limit - 1].rstrip() + "…"


def url() -> str:
    version = os.environ.get("WHATSAPP_API_VERSION", "").strip().strip("/")   # puste = domyślna wersja aplikacji Meta
    return "https://graph.facebook.com/" + (version + "/" if version else "") + os.environ["WHATSAPP_PHONE_ID"] + "/messages"


def payload(item: dict) -> dict:
    head = f"{item['priority']}: {item['subject']}"
    body = item.get("short") or item["text"]
    link = item.get("link") or "panel aplikacji (ustaw APP_URL, żeby dostawać link)"
    params = [compact(head, HEAD_MAX), compact(body, BODY_MAX), compact(link, 200)]
    return {"messaging_product": "whatsapp", "to": re.sub(r"\D", "", os.environ["WHATSAPP_TO"]), "type": "template",
            "template": {"name": os.environ.get("WHATSAPP_TEMPLATE") or "ri_alert",
                         "language": {"code": os.environ.get("WHATSAPP_LANG") or "pl"},
                         "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}]}}


def _post(endpoint: str, doc: dict, token: str) -> dict:
    req = urllib.request.Request(endpoint, data=json.dumps(doc).encode("utf-8"),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:   # treść błędu Meta bez tokenu i numeru
        try:
            err = json.loads(exc.read().decode("utf-8")).get("error", {})
            raise RuntimeError(f"WhatsApp API {exc.code}: {err.get('message', '')[:200]} (kod {err.get('code')})") from None
        except (ValueError, AttributeError):
            raise RuntimeError(f"WhatsApp API {exc.code}") from None


def send(item: dict, post=_post) -> str:
    """Zwraca identyfikator wiadomości nadany przez Meta. To przyjęcie do wysyłki, nie dostarczenie."""
    res = post(url(), payload(item), os.environ["WHATSAPP_TOKEN"])
    ids = [m.get("id") for m in res.get("messages", []) if m.get("id")]
    if not ids:
        raise RuntimeError("WhatsApp API nie zwróciło identyfikatora wiadomości")
    return ids[0]


def verify(query: dict) -> str | None:
    """Jednorazowa weryfikacja adresu webhooka przez Meta. Zwraca tekst do odesłania albo None."""
    token = os.environ.get("WHATSAPP_VERIFY_TOKEN")
    if token and query.get("hub.mode") == "subscribe" and hmac.compare_digest(query.get("hub.verify_token", ""), token):
        return query.get("hub.challenge", "")
    return None


def signature_ok(body: bytes, header: str | None) -> bool:
    secret = os.environ.get("WHATSAPP_APP_SECRET")
    if not secret or not header:
        return False
    want = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(want, header)


def statuses(doc: dict) -> list[dict]:
    """Statusy dostarczenia z webhooka: [{'id', 'status', 'error'}]."""
    out = []
    for entry in doc.get("entry", []):
        for ch in entry.get("changes", []):
            for s in (ch.get("value") or {}).get("statuses", []):
                err = "; ".join(str(e.get("title") or e.get("message") or e.get("code")) for e in s.get("errors", []))
                if s.get("id") and s.get("status") in STATUS_PL:
                    out.append({"id": s["id"], "status": STATUS_PL[s["status"]], "error": err[:200]})
    return out
