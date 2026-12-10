"""Web Push: powiadomienia systemowe z przeglądarki, jako kanał obok Telegrama i WhatsAppa.

Wymaga biblioteki pywebpush i kluczy VAPID w .env (wygenerujesz je: python -m market_reporter.webpush).
Przeglądarka zapisuje się przyciskiem w zakładce Alerty panelu lokalnego; subskrypcje leżą w pliku na Twoim komputerze.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

_lock = threading.Lock()


def path() -> Path:
    return Path(os.environ.get("RI_PUSH_FILE", "state/push_subscriptions.json"))


def load() -> list[dict]:
    try:
        return json.loads(path().read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _save(subs: list[dict]) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(subs), encoding="utf-8")
    os.replace(tmp, p)


def public_key() -> str | None:
    return os.environ.get("VAPID_PUBLIC_KEY") or None


def configured() -> bool:
    return bool(public_key() and os.environ.get("VAPID_PRIVATE_KEY") and os.environ.get("VAPID_SUBJECT"))


def enabled() -> bool:
    return configured() and bool(load())


def subscribe(sub: dict) -> bool:
    keys = sub.get("keys") or {}
    if not (str(sub.get("endpoint", "")).startswith("https://") and keys.get("p256dh") and keys.get("auth")):
        return False
    with _lock:
        subs = [s for s in load() if s["endpoint"] != sub["endpoint"]]
        subs.append({"endpoint": sub["endpoint"], "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}})
        _save(subs[-10:])
    return True


def _push(sub: dict, data: str) -> None:
    from pywebpush import webpush

    webpush(subscription_info=sub, data=data, vapid_private_key=os.environ["VAPID_PRIVATE_KEY"],
            vapid_claims={"sub": os.environ["VAPID_SUBJECT"]}, ttl=3600)


def send(item: dict, push=_push) -> None:
    """Wysyła do wszystkich zapisanych przeglądarek. Wygasłe subskrypcje usuwa. Błąd, gdy nie udało się do żadnej."""
    data = json.dumps({"title": f"{item['priority']}: {item['subject']}"[:120],
                       "body": (item.get("short") or item["text"])[:300], "url": item.get("link") or "/alerty/"},
                      ensure_ascii=False)
    ok, gone, last = 0, [], None
    for sub in load():
        try:
            push(sub, data)
            ok += 1
        except Exception as exc:
            last = exc
            if getattr(getattr(exc, "response", None), "status_code", None) in (404, 410):
                gone.append(sub["endpoint"])
    if gone:
        with _lock:
            _save([s for s in load() if s["endpoint"] not in gone])
    if not ok:
        raise RuntimeError(f"Web Push: {str(last)[:150] if last else 'brak subskrypcji'}")


def generate() -> tuple[str, str]:
    """Nowa para kluczy VAPID: (publiczny, prywatny) w formacie dla .env."""
    import base64

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    enc = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return enc(pub), enc(key.private_numbers().private_value.to_bytes(32, "big"))


if __name__ == "__main__":
    pub, priv = generate()
    print("Dopisz do pliku .env (klucza prywatnego nikomu nie pokazuj):")
    print(f"VAPID_PUBLIC_KEY={pub}\nVAPID_PRIVATE_KEY={priv}\nVAPID_SUBJECT=mailto:TWOJ_ADRES_EMAIL")
