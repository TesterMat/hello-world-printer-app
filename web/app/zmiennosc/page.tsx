"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Badge, Card, NoData, Page } from "@/components/ui";
import { Num, Pills } from "@/components/fields";
import { num, plTime, useJson, useStored } from "@/lib/data";
import { SIM_DEFAULT, breakEven, simulate, type Sim } from "@/lib/sim";

type Stats = { sessions: number; from: string; to: string; amp_mean: number; amp_median: number; amp_p10: number; amp_p90: number;
  ret_std: number | null; ret_std_annual: number | null; big_moves: Record<string, number>; change: number; low: number; high: number; max_drawdown: number };
type Band = { sessions: number; low: number; high: number; width: number; returns: number; return_sessions_median: number | null;
  breakouts: number; failed_returns: number; left: boolean; position: string; method?: string };
type Backtest = { trials: number; successes?: number; from: string; to: string; cost_pct: number; ret_median?: number; ret_worst?: number; ret_best?: number; hold_median?: number };
type Profile = {
  ticker: string; name: string; country?: string; region?: string; sector?: string; type?: string; currency: string; price: number; as_of: string;
  low_52w: number; high_52w: number; heat: [string, number, number][]; stats: Record<string, Stats | null>; band: Band | null;
  last: { open: number; high: number; low: number; close: number; range: number; amplitude: number; change: number; from_peak: number; volume: number; turnover: number | null };
  liquidity: { turnover_avg20: number | null; turnover_ratio: number | null; zero_volume_days20: number; gap_avg: number | null; gap_max: number | null; level: string; note: string };
  regime: string[]; backtest: Backtest | null;
};
type Rank = {
  ticker: string; name: string; sector?: string; price: number; currency: string; range5: [number, number] | null; amp_mean20: number; amp_today: number;
  band: Partial<Band> | null; turnover_avg20: number | null; liquidity: string; valuation: { value: number; low: number | null; high: number | null; note: string } | null;
  events: string[]; upcoming: string[]; result_after_costs: { trials: number; successes: number; ret_median: number; ret_worst: number; cost_pct: number } | null | 0;
  adverse: string; pro: string[]; con: string[]; quality: string;
};
type Vol = { updated: string; source: string; windows: number[]; assumed_cost_pct: number; missing: string[]; ranking: Rank[]; profiles: Profile[]; disclaimer: string };
type Intraday = { days: number; buckets: { bucket: string; days: number; amp_mean: number | null; volume_share: number | null }[]; note: string; source: string; error?: string };

const TURNOVER = { "Bez progu": 0, "od 5 mln": 5e6, "od 50 mln": 5e7, "od 500 mln": 5e8 } as const;
const WINDOWS = ["1", "5", "20", "60", "365"] as const;
const big = (v?: number | null) => (v == null ? "—" : v >= 1e9 ? `${num(v / 1e9, 1)} mld` : v >= 1e6 ? `${num(v / 1e6, 1)} mln` : num(v, 0));
// Jedna barwa, od jasnej do ciemnej: im większa amplituda, tym mocniejszy kolor. Kolor to skala ruchu, nie ocena spółki.
const STEPS = ["#12233a", "#16395f", "#1b5187", "#216bb0", "#3b8fd6", "#8cc4f2"];
const LIMITS = [1, 2, 3, 5, 8];
const shade = (amp: number) => STEPS[LIMITS.findIndex((l) => amp < l) === -1 ? 5 : LIMITS.findIndex((l) => amp < l)];
const shift = (date: string, days: number) => { const d = new Date(date); d.setDate(d.getDate() + days); return d.toISOString().slice(0, 10); };

function Simulator({ p }: { p: Profile | undefined }) {
  const [s, setS] = useStored<Sim>("symulator-zmiennosci", SIM_DEFAULT);
  const set = (x: Partial<Sim>) => setS({ ...s, ...x });
  const r = simulate(s), be = breakEven(s);
  return (
    <Card title="Symulator wyniku po kosztach">
      <p className="mb-3 text-sm text-neutral-400">Wpisz dowolne ceny – historyczne albo hipotetyczne – i koszty z tabeli opłat swojego brokera. Pola kosztów są puste, bo nie zgaduję cudzych cenników. Symulator niczego nie kupuje.</p>
      {p?.band && <button onClick={() => set({ buy: p.band!.low, sell: p.band!.high })} className="mb-3 rounded-lg border border-neutral-700 px-3 py-1.5 text-sm hover:bg-neutral-800">Wstaw zakres {p.ticker}: {num(p.band.low)}–{num(p.band.high)} {p.currency}</button>}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Num label="Kapitał (waluta rachunku)" v={s.capital} on={(v) => set({ capital: v })} />
        <Num label="Cena zakupu" v={s.buy} on={(v) => set({ buy: v })} />
        <Num label="Cena sprzedaży" v={s.sell} on={(v) => set({ sell: v })} />
        <Num label="Kurs: ile waluty rachunku za 1 jednostkę waluty akcji" v={s.fx} on={(v) => set({ fx: v })} />
        <Num label="Koszt przewalutowania, % w każdą stronę" v={s.fxCost} on={(v) => set({ fxCost: v })} />
        <Num label="Prowizja, % wartości zlecenia" v={s.commission} on={(v) => set({ commission: v })} />
        <Num label="Prowizja minimalna" v={s.commissionMin} on={(v) => set({ commissionMin: v })} />
        <Num label="Miesięczny obrót bez prowizji (0 = brak)" v={s.freeLimit} on={(v) => set({ freeLimit: v })} />
        <Num label="Obrót już wykorzystany w tym miesiącu" v={s.usedTurnover} on={(v) => set({ usedTurnover: v })} />
        <Num label="Spread, % ceny" v={s.spread} on={(v) => set({ spread: v })} />
        <Num label="Poślizg, % w każdą stronę" v={s.slippage} on={(v) => set({ slippage: v })} />
        <label className="flex items-end gap-2 pb-2 text-sm text-neutral-300"><input type="checkbox" checked={s.fractional} onChange={(e) => set({ fractional: e.target.checked })} className="!w-auto" /> akcje ułamkowe</label>
      </div>
      {r && s.sell > 0 ? (
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm md:grid-cols-4">
          <div><dt className="text-xs text-neutral-500">Liczba akcji</dt><dd className="tabular-nums">{num(r.shares, s.fractional ? 4 : 0)}</dd></div>
          <div><dt className="text-xs text-neutral-500">Wynik po kosztach</dt><dd className="text-lg font-semibold tabular-nums">{r.result >= 0 ? "+" : "−"}{num(Math.abs(r.result))} ({r.ret >= 0 ? "+" : "−"}{num(Math.abs(r.ret))}%)</dd></div>
          <div><dt className="text-xs text-neutral-500">Zmiana ceny przed kosztami</dt><dd className="tabular-nums">{num(r.gross)}%</dd></div>
          <div><dt className="text-xs text-neutral-500">Próg rentowności (cena sprzedaży)</dt><dd className="tabular-nums">{be ? num(be) : "—"}</dd></div>
          <div><dt className="text-xs text-neutral-500">Prowizje łącznie</dt><dd className="tabular-nums">{num(r.fees)}</dd></div>
          <div><dt className="text-xs text-neutral-500">Niewykorzystana gotówka</dt><dd className="tabular-nums">{num(r.unused)}</dd></div>
        </dl>
      ) : <p className="mt-4 text-sm text-neutral-500">Wpisz kapitał, cenę zakupu i cenę sprzedaży.</p>}
      <p className="mt-3 text-xs text-neutral-500">Wynik przed podatkiem. Zakłada, że oba zlecenia wykonają się dokładnie po wpisanych cenach – minimum i maksimum z wykresu rzadko da się trafić.</p>
    </Card>
  );
}

function Detail({ p, cost }: { p: Profile; cost: number }) {
  const [it, setIt] = useState<Intraday | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => { setBusy(true); fetch(`/api/intraday?t=${encodeURIComponent(p.ticker)}`).then((r) => r.json()).then(setIt).catch(() => setIt({ error: "Analiza pór dnia działa tylko w panelu lokalnym (agent na Twoim komputerze)." } as Intraday)).finally(() => setBusy(false)); };
  const b = p.band, bt = p.backtest, l = p.last;
  return (
    <Card title={`${p.name} (${p.ticker}) – zmienność`}>
      <div className="space-y-4 text-sm">
        <p>Sesja {p.as_of}: otwarcie {num(l.open)}, maksimum {num(l.high)}, minimum {num(l.low)}, zamknięcie {num(l.close)} {p.currency}. Zakres {num(l.range)} {p.currency}, amplituda {num(l.amplitude)}%, zmiana od poprzedniego zamknięcia {num(l.change)}%, {num(l.from_peak, 1)}% od maksimum z roku. Obrót {big(l.turnover)} {p.currency}. Spread: brak danych w źródle.</p>
        <div className="overflow-x-auto">
          <table className="w-full text-right text-xs tabular-nums">
            <thead className="text-neutral-500"><tr><th className="text-left font-normal">Sesje</th><th className="font-normal">Amplituda śr.</th><th className="font-normal">Mediana</th><th className="font-normal">10–90 perc.</th><th className="font-normal">Zmienność stóp zwrotu (dzienna)</th><th className="font-normal">Ruchy ≥3% / ≥5%</th><th className="font-normal">Zmiana</th><th className="font-normal">Maks. obsunięcie</th></tr></thead>
            <tbody>{Object.entries(p.stats).map(([n, s]) => s && (
              <tr key={n} className="border-t border-neutral-800"><td className="py-1 text-left">{n}</td><td>{num(s.amp_mean)}%</td><td>{num(s.amp_median)}%</td><td>{num(s.amp_p10)}–{num(s.amp_p90)}%</td><td>{s.ret_std == null ? "—" : `${num(s.ret_std)}%`}</td><td>{s.big_moves["3"]} / {s.big_moves["5"]}</td><td>{num(s.change)}%</td><td>{num(s.max_drawdown)}%</td></tr>
            ))}</tbody>
          </table>
        </div>
        <p className="text-xs text-neutral-500">Jednostka: sesje giełdowe. Amplituda to zakres w ciągu dnia; zmienność stóp zwrotu to odchylenie standardowe zmian z zamknięcia na zamknięcie – to dwie różne miary. Okna dłuższe niż historia spółki są pominięte.</p>
        {b ? (
          <p><b>Powtarzający się zakres</b> ({b.sessions} sesji, {b.method}): {num(b.low)}–{num(b.high)} {p.currency} (szerokość {num(b.width, 1)}%). Przejść od jednej granicy do drugiej: {b.returns}{b.return_sessions_median ? `, typowo po ${b.return_sessions_median} sesjach` : ""}. Wybić poza zakres: {b.breakouts}, w tym nieudanych powrotów: {b.failed_returns}. Kurs jest teraz {b.position}{b.left ? " od co najmniej 10 sesji" : ""}. To opis przeszłości – zakres nie musi obowiązywać dalej.</p>
        ) : <p className="text-neutral-400">Powtarzający się zakres: nie wykryto (kurs nie trzymał się wyraźnego przedziału).</p>}
        <p><b>Płynność:</b> <Badge kind={p.liquidity.level === "wysoka" ? "ok" : p.liquidity.level === "średnia" ? "warn" : "bad"}>{p.liquidity.level}</Badge> średni obrót z 20 sesji {big(p.liquidity.turnover_avg20)} {p.currency}{p.liquidity.turnover_ratio ? ` (${num(p.liquidity.turnover_ratio, 1)}× średniej rocznej)` : ""}, dni bez obrotu: {p.liquidity.zero_volume_days20}, luka na otwarciu średnio {num(p.liquidity.gap_avg)}%, największa {num(p.liquidity.gap_max)}%. {p.liquidity.note}</p>
        {p.regime.length > 0 && (
          <div className="rounded-lg border border-amber-800/60 bg-amber-950/30 p-3">
            <b>⚠ Zachowanie kursu mogło się zmienić</b>
            <ul className="mt-1 list-disc pl-5">{p.regime.map((f, i) => <li key={i}>{f}</li>)}</ul>
            <p className="mt-1 text-xs text-neutral-400">Kupowanie „bo zawsze odbijało od tego poziomu” jest błędem, jeśli zmieniły się fundamenty. Sprawdź wyniki, kontrakty i emisje akcji w panelu spółki.</p>
          </div>
        )}
        {bt && (
          <p><b>Test historyczny</b> ({bt.from} – {bt.to}): hipoteza „kup przy dolnej granicy zakresu, sprzedaj przy górnej”. {bt.trials === 0 ? "Żadnej próby w tym okresie." : `Prób: ${bt.trials}, zakończonych powrotem: ${bt.successes}. Wynik po założonym koszcie ${num(cost, 1)}%: mediana ${num(bt.ret_median)}%, najgorsza ${num(bt.ret_worst)}%, najlepsza ${num(bt.ret_best)}%; typowy czas ${bt.hold_median} sesji.`} Granice liczone tylko z wcześniejszych sesji, transakcje po otwarciu następnej sesji, nieudane próby wliczone. {bt.trials < 5 ? "Tak mała liczba prób niczego nie dowodzi." : "Wynik z przeszłości nie przenosi się na przyszłość."}</p>
        )}
        <div>
          <button onClick={load} disabled={busy} className="rounded-lg border border-neutral-700 px-3 py-1.5 hover:bg-neutral-800">{busy ? "Liczę…" : "Pokaż zachowanie w porach dnia"}</button>
          {it?.error && <p className="mt-2 text-amber-300">{it.error}</p>}
          {it?.buckets && (
            <div className="mt-2">
              <table className="w-full max-w-xl text-right text-xs tabular-nums">
                <thead className="text-neutral-500"><tr><th className="text-left font-normal">Pora (czas Nowego Jorku)</th><th className="font-normal">Średnia amplituda</th><th className="font-normal">Udział w wolumenie</th><th className="font-normal">Dni</th></tr></thead>
                <tbody>{it.buckets.map((x) => <tr key={x.bucket} className="border-t border-neutral-800"><td className="py-1 text-left">{x.bucket}</td><td>{x.amp_mean == null ? "—" : `${num(x.amp_mean)}%`}</td><td>{x.volume_share == null ? "—" : `${num(x.volume_share, 1)}%`}</td><td>{x.days}</td></tr>)}</tbody>
              </table>
              <p className="mt-1 text-xs text-neutral-500">{it.source}. {it.note}</p>
            </div>
          )}
        </div>
        <Link href={`/wykres/?t=${encodeURIComponent(p.ticker)}`} className="text-sky-400 underline">Otwórz panel spółki z wykresem i wydarzeniami →</Link>
      </div>
    </Card>
  );
}

export default function VolatilityPage() {
  const { data } = useJson<Vol>("volatility.json");
  const [sector, setSector] = useState("Wszystkie branże");
  const [region, setRegion] = useState("Wszystkie regiony");
  const [win, setWin] = useState<(typeof WINDOWS)[number]>("20");
  const [turn, setTurn] = useState<keyof typeof TURNOVER>("Bez progu");
  const [picked, setPicked] = useState("");
  const [all, setAll] = useState(false);
  const [tip, setTip] = useState("");
  const rows = useMemo(() => (data?.profiles || [])
    .filter((p) => (sector === "Wszystkie branże" || p.sector === sector) && (region === "Wszystkie regiony" || p.region === region) && (p.liquidity.turnover_avg20 || 0) >= TURNOVER[turn] && p.stats[win])
    .sort((a, b) => b.stats[win]!.amp_mean - a.stats[win]!.amp_mean), [data, sector, region, win, turn]);
  if (!data?.profiles?.length) return <Page title="Zmienność"><Card><NoData what="statystyki zmienności pojawią się po pierwszym cyklu agenta z pobranymi wykresami" /></Card></Page>;
  const sectors = ["Wszystkie branże", ...Array.from(new Set(data.profiles.map((p) => p.sector).filter(Boolean) as string[]))];
  const regions = ["Wszystkie regiony", ...Array.from(new Set(data.profiles.map((p) => p.region).filter(Boolean) as string[]))];
  const sel = data.profiles.find((p) => p.ticker === picked);
  const shown = all ? rows : rows.slice(0, 30);
  const dates = (rows[0]?.heat || []).slice(-20).map((h) => h[0]);
  return (
    <Page title="Zmienność">
      <p className="text-sm text-neutral-400">{data.disclaimer} Amplituda dzienna to (maksimum − minimum) / minimum – nie jest zyskiem, który da się osiągnąć. {data.source}, stan na {plTime(data.updated)}. Brak w źródle: {data.missing.join(", ")}.</p>

      <Card title="Sytuacje do analizy na dziś">
        <p className="mb-3 text-sm text-neutral-400">Kolejność wynika z nietypowości dzisiejszego ruchu, liczby wydarzeń i położenia względem zakresu. To nie jest lista zakupów; spółki o niskiej płynności są pominięte.</p>
        {data.ranking.length ? <ol className="space-y-3">{data.ranking.map((r, i) => (
          <li key={r.ticker} className="rounded-lg border border-neutral-800 p-3 text-sm">
            <div className="flex flex-wrap items-baseline gap-2">
              <span className="text-neutral-500">{i + 1}.</span>
              <button onClick={() => setPicked(r.ticker)} className="font-semibold underline decoration-neutral-600">{r.name} ({r.ticker})</button>
              <span className="tabular-nums">{num(r.price)} {r.currency}</span>
              <span className="text-xs text-neutral-500">{r.sector}</span>
              <Badge kind={r.liquidity === "wysoka" ? "ok" : "warn"}>płynność {r.liquidity}</Badge>
            </div>
            <p className="mt-1 text-neutral-300">Zakres 5 sesji: {r.range5 ? `${num(r.range5[0])}–${num(r.range5[1])}` : "—"} · amplituda dziś {num(r.amp_today)}%, średnia z 20 sesji {num(r.amp_mean20)}% · obrót {big(r.turnover_avg20)} {r.currency}
              {r.band ? ` · zakres ${num(r.band.low)}–${num(r.band.high)}: ${r.band.returns} przejść, ${r.band.failed_returns} nieudanych powrotów, kurs ${r.band.position}` : " · bez wyraźnego zakresu"}
              {r.valuation ? ` · wycena z modelu ${num(r.valuation.value)} USD (${num(r.valuation.low)}–${num(r.valuation.high)}; ${r.valuation.note})` : " · wycena: brak modelu"}.</p>
            {r.result_after_costs ? <p className="text-neutral-300">Test historyczny po koszcie {num(r.result_after_costs.cost_pct, 1)}%: {r.result_after_costs.successes} z {r.result_after_costs.trials} prób udanych, mediana {num(r.result_after_costs.ret_median)}%, najgorsza {num(r.result_after_costs.ret_worst)}%.</p> : <p className="text-neutral-400">Test historyczny: brak prób.</p>}
            <p className="text-neutral-300"><b>Scenariusz niekorzystny:</b> {r.adverse}</p>
            {r.events.length > 0 && <p><b>Wydarzenia (48 h):</b> {r.events.join(" · ")}</p>}
            {r.upcoming.length > 0 && <p><b>Nadchodzi:</b> {r.upcoming.join(" · ")}</p>}
            {r.pro.length > 0 && <p><b>Za:</b> {r.pro.join(" ")}</p>}
            {r.con.length > 0 && <p><b>Przeciw:</b> {r.con.join(" ")}</p>}
            <p className="text-xs text-neutral-500">{r.quality}</p>
          </li>
        ))}</ol> : <NoData what="żadna spółka nie spełnia progu płynności" />}
      </Card>

      <Card title="Mapa zmienności – ostatnie 20 sesji">
        <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
          <label className="text-xs text-neutral-400">Branża <select value={sector} onChange={(e) => setSector(e.target.value)} className="ml-1 !w-auto">{sectors.map((s) => <option key={s}>{s}</option>)}</select></label>
          <label className="text-xs text-neutral-400">Region <select value={region} onChange={(e) => setRegion(e.target.value)} className="ml-1 !w-auto">{regions.map((s) => <option key={s}>{s}</option>)}</select></label>
          <label className="text-xs text-neutral-400">Średni obrót dzienny <select value={turn} onChange={(e) => setTurn(e.target.value as keyof typeof TURNOVER)} className="ml-1 !w-auto">{Object.keys(TURNOVER).map((s) => <option key={s}>{s}</option>)}</select></label>
          <span className="text-xs text-neutral-400">Sortuj wg średniej amplitudy z sesji:</span><Pills items={WINDOWS} value={win} on={setWin} />
        </div>
        <div className="mb-2 flex flex-wrap items-center gap-2 text-xs text-neutral-400">
          <span>Amplituda dnia:</span>
          {STEPS.map((c, i) => <span key={c} className="flex items-center gap-1"><span className="inline-block h-3 w-5 rounded-sm" style={{ background: c }} />{i === 0 ? "poniżej 1%" : i === 5 ? "od 8%" : `${LIMITS[i - 1]}–${LIMITS[i]}%`}</span>)}
          <span className="ml-auto min-h-4 text-neutral-200" aria-live="polite">{tip}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="border-separate border-spacing-[2px] text-xs">
            <thead><tr><th /><th className="px-2 text-right font-normal text-neutral-500">śr. {win} s.</th>{dates.map((d) => <th key={d} className="w-6 font-normal text-neutral-600"><span className="block origin-bottom-left translate-x-3 -rotate-60 whitespace-nowrap text-[9px]">{d.slice(5)}</span></th>)}</tr></thead>
            <tbody>{shown.map((p) => (
              <tr key={p.ticker}>
                <th className="max-w-40 truncate pr-2 text-left font-normal"><button onClick={() => setPicked(p.ticker)} className={`underline decoration-neutral-700 ${picked === p.ticker ? "text-sky-400" : ""}`} title={p.name}>{p.ticker}</button></th>
                <td className="px-2 text-right tabular-nums text-neutral-300">{num(p.stats[win]!.amp_mean, 1)}%</td>
                {p.heat.slice(-20).map(([d, amp, chg]) => {
                  const label = `${p.ticker} ${d}: amplituda ${num(amp)}%, zmiana ${chg > 0 ? "+" : ""}${num(chg)}%`;
                  return <td key={d} className="p-0"><Link href={`/wykres/?t=${encodeURIComponent(p.ticker)}&od=${shift(d, -15)}&do=${shift(d, 15)}`} aria-label={label} title={label} onMouseEnter={() => setTip(label)} onFocus={() => setTip(label)} className="block h-6 w-6 rounded-sm hover:outline hover:outline-2 hover:outline-neutral-200" style={{ background: shade(amp) }} /></td>;
                })}
              </tr>
            ))}</tbody>
          </table>
        </div>
        {rows.length > 30 && <button onClick={() => setAll(!all)} className="mt-3 text-sm text-sky-400 underline">{all ? "Pokaż 30 najbardziej zmiennych" : `Pokaż wszystkie (${rows.length})`}</button>}
        <p className="mt-3 text-xs text-neutral-500">Kliknięcie komórki otwiera wykres spółki wokół tej sesji z zaznaczonymi wydarzeniami. Kliknięcie symbolu pokazuje statystyki poniżej. Filtra kapitalizacji nie ma – źródło jej nie podaje dla całej listy.</p>
      </Card>

      {sel && <Detail key={sel.ticker} p={sel} cost={data.assumed_cost_pct} />}
      <Simulator p={sel} />
    </Page>
  );
}
