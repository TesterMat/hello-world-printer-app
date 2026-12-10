"use client";
import { useEffect, useState } from "react";
import { Card, Src } from "@/components/ui";
import { BASE, num, pct, tone } from "@/lib/data";

type LiveTicker = { price: number; prev_close: number | null; change_pct: number | null; as_of?: string; points?: [number, number][] };
type Live = { updated: string; interval: number; source: string; tickers: Record<string, LiveTicker> };

/** Czyta data/live.json co sekundę. Plik istnieje tylko, gdy agent działa lokalnie z kluczami Alpaca. */
export function useLive() {
  const [live, setLive] = useState<Live | null>(null);
  const [now, setNow] = useState(0);
  useEffect(() => {
    let alive = true, misses = 0, timer: ReturnType<typeof setTimeout>;
    const load = () => {
      fetch(`${BASE}/data/live.json`, { cache: "no-store" })
        .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
        .then((d) => { misses = 0; if (alive) setLive(d); })
        .catch(() => { misses += 1; })
        .finally(() => { if (alive) { setNow(Date.now()); timer = setTimeout(load, misses > 5 ? 30000 : 1000); } });
    };
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, []);
  return { live, now };
}

function Spark({ points, prev }: { points: [number, number][]; prev: number | null }) {
  if (points.length < 2) return <p className="text-xs text-neutral-500">Zbieram pierwsze odczyty…</p>;
  const W = 340, H = 90;
  const vals = points.map((p) => p[1]);
  const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || hi * 0.001 || 1;
  const t0 = points[0][0], t1 = points[points.length - 1][0] || t0 + 1;
  const x = (t: number) => ((t - t0) / (t1 - t0 || 1)) * W;
  const y = (v: number) => 6 + (1 - (v - lo) / span) * (H - 12);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
  const up = prev == null || vals[vals.length - 1] >= prev;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Kurs z ostatnich minut">
      <path d={d} fill="none" stroke={up ? "#34d399" : "#f87171"} strokeWidth="1.5" />
      <text x="2" y="10" fontSize="9" fill="#888">{num(hi)}</text>
      <text x="2" y={H - 2} fontSize="9" fill="#888">{num(lo)}</text>
    </svg>
  );
}

export function LiveCard() {
  const { live, now } = useLive();
  if (!live) return null;
  const age = Math.max(0, Math.round((now - Date.parse(live.updated)) / 1000));
  const stale = age > 10;
  const charts = Object.entries(live.tickers).filter(([, t]) => t.points);
  return (
    <Card title="Na żywo" right={<span className={`text-xs ${stale ? "text-amber-400" : "text-emerald-400"}`}>{stale ? `brak odczytu od ${age} s` : "● odczyt co sekundę"}</span>}>
      {stale && <p className="mb-2 text-xs text-amber-400">Agent nie przysyła nowych cen. Sprawdź, czy program działa i czy jest internet.</p>}
      <ul className="divide-y divide-neutral-800">
        {charts.map(([t, q]) => (
          <li key={t} className="py-2">
            <div className="flex items-baseline justify-between tabular-nums">
              <span className="font-semibold">{t}</span>
              <span className="text-lg">{num(q.price)} <span className={`text-sm ${tone(q.change_pct)}`}>{pct(q.change_pct, 2)}</span></span>
            </div>
            <Spark points={q.points || []} prev={q.prev_close} />
          </li>
        ))}
      </ul>
      <Src>Źródło: {live.source} – transakcje z giełdy IEX, czyli części rynku; cena u brokera może się nieznacznie różnić. Wykres pokazuje ostatnie 15 minut. Poza sesją w USA (15:30–22:00 czasu polskiego) cena stoi w miejscu.</Src>
    </Card>
  );
}
