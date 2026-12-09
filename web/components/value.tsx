"use client";
import { num, plTime } from "@/lib/data";
import { VERDICT_STYLE, deviationText, type Verdict } from "@/lib/verdict";

export function VerdictBadge({ v }: { v: Verdict["verdict"] }) {
  const s = VERDICT_STYLE[v];
  return <span className={`rounded-md px-2 py-0.5 text-[11px] font-bold tracking-wide ${s.cls}`}>{s.label}</span>;
}

export function EvidenceList({ v }: { v: Verdict }) {
  if (!v.value_evidence.length && !v.mood_evidence.length) return null;
  const row = (e: Verdict["value_evidence"][number], i: number) => (
    <li key={i}><span className="text-neutral-500">{plTime(e.time)}</span> {e.text}{" "}
      {e.url ? <a className="text-neutral-500 underline" href={e.url} target="_blank" rel="noreferrer">{e.source}</a> : <span className="text-neutral-500">({e.source})</span>}</li>
  );
  return (
    <div className="mt-2 space-y-2 text-xs">
      {v.value_evidence.length > 0 && <div><div className="font-semibold text-sky-300">Może zmieniać wartość:</div><ul className="list-disc pl-4">{v.value_evidence.slice(0, 4).map(row)}</ul></div>}
      {v.mood_evidence.length > 0 && <div><div className="font-semibold text-amber-300">Wpływa głównie na nastroje:</div><ul className="list-disc pl-4">{v.mood_evidence.slice(0, 4).map(row)}</ul></div>}
    </div>
  );
}

/** Wykres: cena (linia) na tle szacowanej wartości (pozioma linia) i przedziału scenariuszy. */
export function PriceValueChart({ history, value, lo, hi, price }: {
  history: { d: string; c: number }[]; value: number; lo?: number; hi?: number; price?: number;
}) {
  const pts = price ? [...history, { d: new Date().toISOString().slice(0, 10), c: price }] : history;
  if (pts.length < 2) return <p className="text-xs text-neutral-500">Brak historii cen do wykresu (dane pojawią się po najbliższym odświeżeniu).</p>;
  const W = 340, H = 170, L = 44, B = 18;
  const vals = [...pts.map((p) => p.c), value, ...(lo ? [lo] : []), ...(hi ? [hi] : [])];
  const max = Math.max(...vals) * 1.08, min = Math.max(0, Math.min(...vals) * 0.85);
  const x = (i: number) => L + (i / (pts.length - 1)) * (W - L - 4);
  const y = (v: number) => 4 + (1 - (v - min) / (max - min)) * (H - B - 8);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.c).toFixed(1)}`).join(" ");
  const ticks = [min, (min + max) / 2, max];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Cena akcji na tle szacowanej wartości">
      {ticks.map((t, i) => (
        <g key={i}><line x1={L} x2={W - 4} y1={y(t)} y2={y(t)} stroke="#333" strokeDasharray="2 4" />
          <text x={L - 4} y={y(t) + 3} fontSize="9" fill="#888" textAnchor="end">{num(t, 0)}</text></g>
      ))}
      {lo != null && hi != null && <rect x={L} width={W - L - 4} y={y(hi)} height={Math.max(1, y(lo) - y(hi))} fill="#f59e0b" fillOpacity="0.08" />}
      <line x1={L} x2={W - 4} y1={y(value)} y2={y(value)} stroke="#34d399" strokeWidth="1.5" strokeDasharray="6 3" />
      <text x={W - 6} y={y(value) - 4} fontSize="9" fill="#34d399" textAnchor="end">wartość {num(value, 0)}</text>
      <path d={line} fill="none" stroke="#38bdf8" strokeWidth="2" />
      <circle cx={x(pts.length - 1)} cy={y(pts[pts.length - 1].c)} r="3.5" fill="#38bdf8" />
      <text x={L} y={H - 4} fontSize="9" fill="#888">{pts[0].d}</text>
      <text x={W - 4} y={H - 4} fontSize="9" fill="#888" textAnchor="end">dziś</text>
    </svg>
  );
}

/** Tabela: jak daleko cena jest od wartości – dla poziomów wokół wartości i dla bieżącej ceny. */
export function DeviationTable({ value, price }: { value: number; price: number }) {
  const rows = [0.6, 0.8, 0.9, 1, 1.2, 1.5].map((k) => ({ p: value * k, cur: false }));
  rows.push({ p: price, cur: true });
  rows.sort((a, b) => a.p - b.p);
  return (
    <table className="w-full text-sm tabular-nums">
      <thead className="text-xs text-neutral-400"><tr><th className="text-left">Cena rynkowa</th><th className="text-right">Odchylenie od wartości</th><th className="text-right">Margines bezpieczeństwa</th></tr></thead>
      <tbody>{rows.map((r, i) => {
        const d = (r.p / value - 1) * 100, m = (1 - r.p / value) * 100;
        return (
          <tr key={i} className={`border-t border-neutral-800 ${r.cur ? "bg-sky-950 font-semibold" : ""}`}>
            <td className="py-1">{num(r.p)} USD{r.cur && " ← dziś"}</td>
            <td className={`text-right ${d > 0 ? "text-red-400" : d < 0 ? "text-emerald-400" : ""}`}>{d > 0 ? "+" : ""}{d.toFixed(0)}%</td>
            <td className="text-right">{m > 0 ? `${m.toFixed(0)}%` : "brak"}</td>
          </tr>
        );
      })}</tbody>
    </table>
  );
}

export { deviationText };
