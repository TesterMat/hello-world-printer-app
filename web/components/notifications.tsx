"use client";
import { useEffect, useState } from "react";
import { Badge, Card } from "@/components/ui";
import { BASE, plTime, type Data } from "@/lib/data";

const CHANNEL: Record<string, string> = { telegram: "Telegram", whatsapp: "WhatsApp", email: "E-mail", webpush: "Web Push" };
const PRIORITY: Record<string, "ok" | "warn" | "bad" | "neutral"> = { INFORMACJA: "neutral", "OSTRZEŻENIE": "warn", KRYTYCZNE: "bad" };

function statusKind(s: string): "ok" | "warn" | "bad" | "neutral" {
  if (s === "dostarczona" || s === "przeczytana") return "ok";
  if (s === "nieudana") return "bad";
  if (s.startsWith("pominięta") || s === "ponawiam" || s === "w kolejce") return "warn";
  return "neutral";
}

function bytes(b64: string) {
  const raw = atob((b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

/** Zapis tej przeglądarki do powiadomień Web Push. Działa tylko w panelu lokalnym, bo subskrypcję przyjmuje agent. */
function PushButton() {
  const [key, setKey] = useState<string | null | undefined>(undefined);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    fetch("/api/push/key").then((r) => (r.ok ? r.json() : Promise.reject())).then((d) => setKey(d.key)).catch(() => setKey(undefined));
  }, []);
  if (key === undefined) return null; // brak lokalnego agenta (np. wersja na GitHub Pages)
  if (key === null) return <p className="text-xs text-neutral-500">Web Push: brak kluczy VAPID w pliku .env agenta (instrukcja w LOKALNIE.md).</p>;
  const enable = async () => {
    try {
      if (!("serviceWorker" in navigator) || !("PushManager" in window)) return setMsg("Ta przeglądarka nie obsługuje Web Push.");
      if ((await Notification.requestPermission()) !== "granted") return setMsg("Brak zgody na powiadomienia w przeglądarce.");
      const reg = await navigator.serviceWorker.register(`${BASE}/sw.js`);
      await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(key) });
      const res = await fetch("/api/push/subscribe", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(sub) });
      setMsg(res.ok ? "Zapisano. Agent będzie wysyłał powiadomienia do tej przeglądarki." : "Agent odrzucił subskrypcję.");
    } catch {
      setMsg("Nie udało się włączyć powiadomień w tej przeglądarce.");
    }
  };
  return (
    <div className="flex flex-wrap items-center gap-3 text-sm">
      <button onClick={enable} className="rounded-lg border border-neutral-700 px-3 py-1.5 hover:bg-neutral-800">Włącz powiadomienia w tej przeglądarce</button>
      {msg && <span className="text-neutral-400">{msg}</span>}
    </div>
  );
}

export function Delivery({ data }: { data: Data | null | undefined }) {
  const n = data?.notifications;
  const rules = data?.price_rules;
  return (
    <Card title="Powiadomienia: co wysłano i czy doszło">
      <div className="space-y-3 text-sm">
        {rules && (
          <p className="text-neutral-400">
            Progi zmian ceny od poprzedniego zamknięcia: {rules.steps.map((s) => `${s}%`).join(", ")}.
            {rules.rules.length > 0 ? ` Twoje reguły: ${rules.rules.join("; ")}.` : " Własne reguły dodasz komendą /alert w Telegramie."}
          </p>
        )}
        {n && Object.keys(n.health).length > 0 && (
          <div className="flex flex-wrap gap-2">
            {Object.entries(n.health).map(([k, h]) => (
              <Badge key={k} kind={(h.fails || 0) > 0 ? "bad" : "ok"}>
                {CHANNEL[k] || k}: {(h.fails || 0) > 0 ? `błąd (${h.fails} z rzędu)` : `działa, ostatnio ${h.ok ? plTime(h.ok) : "—"}`}
              </Badge>
            ))}
          </div>
        )}
        {n?.items.length ? (
          <ul className="divide-y divide-neutral-800">
            {n.items.slice(0, 25).map((it, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2 py-2">
                <span className="w-24 shrink-0 text-xs text-neutral-500">{plTime(it.time)}</span>
                <Badge kind={PRIORITY[it.priority] || "neutral"}>{it.priority}</Badge>
                {it.link ? <a href={it.link} className="underline decoration-neutral-600">{it.subject}</a> : <span>{it.subject}</span>}
                <span className="ml-auto flex flex-wrap gap-1">
                  {it.skipped && <Badge kind="warn">{it.skipped}</Badge>}
                  {Object.entries(it.channels).map(([k, c]) => (
                    <Badge key={k} kind={statusKind(c.status)}>{CHANNEL[k] || k}: {c.status}</Badge>
                  ))}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-neutral-500">Brak historii powiadomień – agent jeszcze niczego nie wysłał albo działa w starszej wersji.</p>
        )}
        <PushButton />
        <p className="text-xs text-neutral-500">
          „Przyjęta” oznacza, że dostawca przyjął wiadomość do wysyłki. „Dostarczona” pojawia się tylko po potwierdzeniu od WhatsAppa (wymaga webhooka). Telegram i e-mail nie potwierdzają dostarczenia.
        </p>
      </div>
    </Card>
  );
}
