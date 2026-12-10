"use client";
import Link from "next/link";
import { useState } from "react";
import { Card, NoData, Page, Src } from "@/components/ui";
import { Pills } from "@/components/fields";
import { num, pct, plTime, tone, useData, type WorldRow } from "@/lib/data";

const SORTS = ["Największe spadki dziś", "Największe wzrosty dziś", "Najdalej od szczytu", "Miesiąc: spadki", "Nazwa"] as const;
type Sort = (typeof SORTS)[number];

const sorters: Record<Sort, (a: WorldRow, b: WorldRow) => number> = {
  "Największe spadki dziś": (a, b) => (a.change_pct ?? 0) - (b.change_pct ?? 0),
  "Największe wzrosty dziś": (a, b) => (b.change_pct ?? 0) - (a.change_pct ?? 0),
  "Najdalej od szczytu": (a, b) => (a.from_peak ?? 0) - (b.from_peak ?? 0),
  "Miesiąc: spadki": (a, b) => (a.change_1m ?? 0) - (b.change_1m ?? 0),
  "Nazwa": (a, b) => a.name.localeCompare(b.name, "pl"),
};

export default function WorldPage() {
  const { data } = useData();
  const [region, setRegion] = useState("Wszystkie");
  const [sector, setSector] = useState("Wszystkie branże");
  const [sort, setSort] = useState<Sort>("Największe spadki dziś");
  const w = data?.world;
  if (!w?.rows?.length) return <Page title="Świat technologii"><Card><NoData what="notowania spółek z innych krajów pojawią się po pierwszym cyklu agenta" /></Card></Page>;
  const stocks = w.rows.filter((r) => r.type !== "etf"), etfs = w.rows.filter((r) => r.type === "etf");
  const regions = ["Wszystkie", ...Array.from(new Set(stocks.map((r) => r.region)))];
  const sectors = ["Wszystkie branże", ...Array.from(new Set(stocks.map((r) => r.sector)))];
  const rows = stocks.filter((r) => (region === "Wszystkie" || r.region === region) && (sector === "Wszystkie branże" || r.sector === sector)).sort(sorters[sort]);
  const avg = (rs: WorldRow[]) => { const v = rs.map((r) => r.change_pct).filter((x): x is number => x != null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
  return (
    <Page title="Świat technologii">
      <Card title="Regiony dziś">
        <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
          {regions.slice(1).map((r) => { const rs = stocks.filter((x) => x.region === r); const a = avg(rs); return (
            <button key={r} onClick={() => setRegion(r)} className="rounded-lg border border-neutral-800 p-2 text-left">
              <div className="text-xs text-neutral-400">{r} ({rs.length})</div>
              <div className={`text-lg tabular-nums ${tone(a)}`}>{pct(a, 2)}</div>
            </button>); })}
        </div>
        <Src>Prosta średnia dziennych zmian spółek z listy (nie indeks ważony kapitalizacją).</Src>
      </Card>
      <Card title="Branże dziś">
        <ul className="divide-y divide-neutral-800 text-sm">
          {sectors.slice(1).map((sc) => { const rs = stocks.filter((x) => x.sector === sc); const a = avg(rs); return (
            <li key={sc}><button onClick={() => setSector(sc)} className="flex w-full justify-between py-2 text-left">
              <span>{sc} <span className="text-xs text-neutral-500">({rs.length})</span></span>
              <span className={`tabular-nums ${tone(a)}`}>{pct(a, 2)}</span></button></li>); })}
        </ul>
      </Card>
      <Card title={`Spółki (${rows.length})`}>
        <div className="mb-2"><Pills items={regions} value={region} on={setRegion} /></div>
        <div className="mb-2"><Pills items={sectors} value={sector} on={setSector} /></div>
        <div className="mb-3"><Pills items={SORTS} value={sort} on={setSort} /></div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm tabular-nums">
            <thead className="text-left text-xs text-neutral-500">
              <tr><th className="py-1">Spółka</th><th className="text-right">Kurs</th><th className="text-right">Dziś</th><th className="text-right">Miesiąc</th><th className="text-right">Od szczytu</th></tr>
            </thead>
            <tbody className="divide-y divide-neutral-800">
              {rows.map((r) => (
                <tr key={r.ticker}>
                  <td className="py-2"><Link href={`/wykres/?t=${encodeURIComponent(r.ticker)}`} className="font-medium text-sky-300">{r.name}</Link><div className="text-xs text-neutral-500">{r.ticker} · {r.country} · {r.sector}</div></td>
                  <td className="text-right">{num(r.price)} <span className="text-xs text-neutral-500">{r.currency}</span></td>
                  <td className={`text-right ${tone(r.change_pct)}`}>{pct(r.change_pct, 1)}</td>
                  <td className={`text-right ${tone(r.change_1m)}`}>{pct(r.change_1m, 1)}</td>
                  <td className={`text-right ${tone(r.from_peak)}`}>{pct(r.from_peak, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {w.missing?.length > 0 && <p className="mt-3 text-xs text-amber-400">Brak zweryfikowanych danych dla: {w.missing.join(", ")}.</p>}
        <Src>{w.source}. Stan na {plTime(w.updated)}, odświeżane co 30 min. „Od szczytu” liczone od najwyższego zamknięcia z 12 miesięcy. Ceny w walucie giełdy (GBp i ZAc to pensy i centy). Giełdy w Azji i Europie mają inne godziny sesji niż USA. Sygnał przy cenie: napisz do bota np. /kup SAP.DE 180.</Src>
      </Card>
      {etfs.length > 0 && (
        <Card title="Fundusze ETF pod lupą">
          <div className="overflow-x-auto">
            <table className="w-full text-sm tabular-nums">
              <thead className="text-left text-xs text-neutral-500">
                <tr><th className="py-1">Fundusz</th><th className="text-right">Kurs</th><th className="text-right">Miesiąc</th><th className="text-right">3 mies.</th><th className="text-right">Rok</th></tr>
              </thead>
              <tbody className="divide-y divide-neutral-800">
                {etfs.map((r) => (
                  <tr key={r.ticker}>
                    <td className="py-2"><Link href={`/wykres/?t=${encodeURIComponent(r.ticker)}`} className="font-medium text-sky-300">{r.name}</Link><div className="text-xs text-neutral-500">{r.ticker} · {r.theme} · {r.country}</div></td>
                    <td className="text-right">{num(r.price)} <span className="text-xs text-neutral-500">{r.currency}</span></td>
                    <td className={`text-right ${tone(r.change_1m)}`}>{pct(r.change_1m, 1)}</td>
                    <td className={`text-right ${tone(r.change_3m)}`}>{pct(r.change_3m, 1)}</td>
                    <td className={`text-right ${tone(r.change_1y)}`}>{pct(r.change_1y, 1)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Src>Zwroty to zmiana kursu funduszu w danym okresie (bez dywidend i kosztów) i nie zapowiadają przyszłych wyników. Fundusze notowane w USA zwykle nie są dostępne dla inwestorów indywidualnych z UE – odpowiedniki oznaczone „UE (UCITS)” są; sprawdź u swojego brokera. To lista do obserwacji, nie rekomendacja.</Src>
        </Card>
      )}
    </Page>
  );
}
