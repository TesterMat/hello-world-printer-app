"use client";
import Link from "next/link";
import { useState } from "react";
import { Badge, Card, NoData, Page } from "@/components/ui";
import { Num, Pills } from "@/components/fields";
import { num, plTime, useJson, useStored } from "@/lib/data";

type Kind = "ok" | "warn" | "bad" | "neutral";
type I95 = [number, number] | null;
type Item = {
  ticker: string; name: string; sector?: string; price: number; currency: string; as_of: string; valid_until: string; liquidity: string;
  trading: { status: string; why: string[]; horizon_sessions: number };
  investing: { status: string; why: string[]; note?: string };
  contra: string[]; conditions: string[]; sources: string; corr_index: number | null;
  entry_zone: { low: number; high: number; basis: string[]; note: string } | null;
  exit: { target: number | null; invalidation: number | null; rules: string[] };
  risk_reward: { gain: number | null; loss: number | null; ratio: number | null; tail: number | null; gap_max: number | null; asymmetric: boolean };
  recovery: { trials: number; successes?: number; rate?: number; interval95?: I95; by_horizon?: Record<string, { returned: number; interval95: I95 }>;
    wait_median_sessions?: number; drawdown_median?: number; drawdown_worst?: number; period?: string; similarity?: string; note: string };
  expected_value: { kind: string; trials?: number; ev?: number; interval95?: [number, number]; half_means?: (number | null)[]; edge: boolean;
    table?: { p: number; ev: number }[]; break_even_p?: number | null; note: string };
  catalysts: { date: string; title: string; confirmed: boolean; own: boolean; priced_in: string | null }[];
  overreaction: { verdict: string; text: string };
  valuation: { value: number; low: number | null; high: number | null } | null;
  alternatives?: { better_candidates: number; positive_total: number; cash: string };
  critique?: { source: string; undermines: boolean; text: string };
  evidence: { value: string[]; mood: string[] };
};
type Signal = { id: string; time: string; ticker: string; price: number; target: number | null; invalidation: number | null; model: string;
  expected_rate: number | null; outcome?: { kind: string; time: string; price: number; ret: number } };
type Doc = {
  updated: string; model: string; counts: Record<string, number>; items: Item[]; questions: string[]; disclaimer: string;
  performance: { closed: number; open: number; hits: number; hit_rate: number | null; hit_interval95: I95; expected_rate: number | null;
    ret_mean: number | null; ret_worst: number | null; no_action_days: number; days: number; suspended: boolean; note: string };
  journal: { signals: Signal[]; days: { date: string; positive: number; counts: Record<string, number> }[] };
};

const KIND: Record<string, Kind> = { "okazja warunkowa": "ok", obserwuj: "warn", neutralnie: "neutral", unikaj: "bad", "brak danych": "neutral" };
const MODES = ["Krótki termin", "Inwestowanie"] as const;
const i95 = (x?: I95) => (x ? `${num(x[0], 0)}–${num(x[1], 0)}%` : "—");

type Exp = { capital: number; tech: number; position: number; maxLoss: number; fxMove: number };

function Exposure({ a }: { a: Item }) {
  const [e, setE] = useStored<Exp>("symulator-ekspozycji", { capital: 0, tech: 0, position: 0, maxLoss: 2, fxMove: 5 });
  const set = (x: Partial<Exp>) => setE({ ...e, ...x });
  if (!(e.capital > 0) || !(e.position > 0)) {
    return (
      <div>
        <p className="mb-2 text-neutral-400">Wpisz kapitał i hipotetyczną kwotę, żeby zobaczyć wpływ na całość. Dane zostają w tej przeglądarce; aplikacja nie łączy się z rachunkiem.</p>
        <Fields e={e} set={set} />
      </div>
    );
  }
  const foreign = a.currency !== "PLN";
  const scenarios: [string, number][] = [
    ...(a.risk_reward.loss != null ? [["Kurs dochodzi do poziomu podważenia tezy", -a.risk_reward.loss] as [string, number]] : []),
    ["Spadek o 20%", -20], ["Spadek o 40%", -40],
    ...(a.risk_reward.tail != null ? [["Najgorszy przypadek z historii tej spółki", a.risk_reward.tail] as [string, number]] : []),
  ];
  const share = (e.position / e.capital) * 100, techAfter = ((e.tech + e.position) / e.capital) * 100;
  return (
    <div className="space-y-3">
      <Fields e={e} set={set} />
      <p>Pozycja to {num(share, 1)}% kapitału. Spółki technologiczne łącznie: {num(techAfter, 1)}% kapitału{techAfter > 50 ? " – ponad połowa w jednej branży" : ""}.
        {a.corr_index != null && ` Korelacja dziennych zmian z Nasdaq 100 z 60 sesji: ${num(a.corr_index)} – ${a.corr_index >= 0.6 ? "spółka zwykle spada razem z resztą technologii, więc nie rozprasza ryzyka" : "związek z indeksem jest umiarkowany lub słaby"}.`}</p>
      <div className="overflow-x-auto"><table className="w-full min-w-[30rem] max-w-2xl text-right text-xs tabular-nums">
        <thead className="text-neutral-500"><tr><th className="text-left font-normal">Scenariusz</th><th className="font-normal">Strata na pozycji</th>{foreign && <th className="font-normal">z osłabieniem {a.currency} o {num(e.fxMove, 0)}%</th>}<th className="font-normal">% kapitału</th><th className="font-normal">Wobec limitu {num(e.maxLoss, 1)}%</th></tr></thead>
        <tbody>{scenarios.map(([name, pct]) => {
          const withFx = foreign ? (1 + pct / 100) * (1 - e.fxMove / 100) - 1 : pct / 100;
          const loss = e.position * withFx, ofCap = (loss / e.capital) * 100;
          return <tr key={name} className="border-t border-neutral-800"><td className="py-1 text-left">{name} ({num(pct, 0)}%)</td><td>{num(e.position * pct / 100, 0)}</td>{foreign && <td>{num(loss, 0)}</td>}<td>{num(ofCap, 1)}%</td><td>{-ofCap > e.maxLoss ? <Badge kind="bad">przekracza</Badge> : <Badge kind="ok">mieści się</Badge>}</td></tr>;
        })}</tbody>
      </table></div>
      {a.risk_reward.loss != null && e.maxLoss > 0 && <p className="text-neutral-300">Żeby strata przy podważeniu tezy nie przekroczyła {num(e.maxLoss, 1)}% kapitału, pozycja nie powinna być większa niż {num((e.capital * e.maxLoss) / a.risk_reward.loss, 0)} (przed ryzykiem walutowym i lukami cenowymi).</p>}
      <p className="text-xs text-neutral-500">Symulacja, nie zlecenie. Luka cenowa może ominąć poziom podważenia – strata bywa wtedy większa niż w tabeli.</p>
    </div>
  );
}

function Fields({ e, set }: { e: Exp; set: (x: Partial<Exp>) => void }) {
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
      <Num label="Cały kapitał" v={e.capital} on={(v) => set({ capital: v })} />
      <Num label="W tym już w technologii" v={e.tech} on={(v) => set({ tech: v })} />
      <Num label="Hipotetyczna pozycja" v={e.position} on={(v) => set({ position: v })} />
      <Num label="Maks. akceptowana strata, % kapitału" v={e.maxLoss} on={(v) => set({ maxLoss: v })} />
      <Num label="Założone osłabienie waluty akcji, %" v={e.fxMove} on={(v) => set({ fxMove: v })} />
    </div>
  );
}

function Detail({ a, mode, q }: { a: Item; mode: (typeof MODES)[number]; q: string[] }) {
  const m = mode === "Krótki termin" ? a.trading : a.investing;
  const rr = a.risk_reward, ev = a.expected_value, rec = a.recovery;
  const A = ({ n, children }: { n: number; children: React.ReactNode }) => (<div><dt className="font-semibold text-neutral-200">{q[n]}</dt><dd className="mt-1 space-y-1 text-neutral-300">{children}</dd></div>);
  return (
    <dl className="mt-3 space-y-4 border-t border-neutral-800 pt-3 text-sm">
      <A n={0}>{m.why.map((w, i) => <p key={i}>{w}</p>)}{a.investing.note && mode === "Inwestowanie" && <p className="text-xs text-neutral-500">{a.investing.note}</p>}</A>
      <A n={1}>
        {a.entry_zone ? <p>Hipotetyczna strefa wejścia: {num(a.entry_zone.low)}–{num(a.entry_zone.high)} {a.currency} ({a.entry_zone.basis.join("; ")}). {a.entry_zone.note}</p> : <p>Brak strefy wejścia – kurs nie trzyma wyraźnego zakresu albo go opuścił.</p>}
        <p>{a.overreaction.text}</p>
        {a.catalysts.length ? <ul className="list-disc pl-5">{a.catalysts.map((c, i) => <li key={i}>{c.date}: {c.title} ({c.confirmed ? "termin potwierdzony" : "termin niepotwierdzony"}){c.priced_in ? ` – ${c.priced_in}` : ""}</li>)}</ul> : <p>Brak wydarzeń w kalendarzu na najbliższe 14 dni.</p>}
      </A>
      <A n={2}>
        {rec.trials ? <p>Powroty do górnej granicy zakresu ({rec.period}): {rec.successes} z {rec.trials} prób, czyli {num(rec.rate, 0)}% (przedział 95%: {i95(rec.interval95)}). W 10 / 20 / 60 sesji wróciło: {["10", "20", "60"].map((h) => rec.by_horizon?.[h]?.returned ?? "—").join(" / ")}. Typowe czekanie {rec.wait_median_sessions} sesji; po drodze kurs spadał typowo o {num(rec.drawdown_median, 1)}%, najgorzej o {num(rec.drawdown_worst, 1)}%.</p> : null}
        <p>{rec.similarity} {rec.note}</p>
        {a.evidence.value.concat(a.evidence.mood).length > 0 && <p>Z bazy agenta (48 h): {a.evidence.value.concat(a.evidence.mood).join(" · ")}</p>}
        <p className="text-xs text-neutral-500">Źródła: {a.sources}</p>
      </A>
      <A n={3}>
        {ev.kind === "z historii" && <p>Średni wynik prób historycznych po kosztach: {num(ev.ev)}% (przedział 95%: {num(ev.interval95?.[0])} do {num(ev.interval95?.[1])}%); starsza i nowsza połowa historii: {num(ev.half_means?.[0])}% i {num(ev.half_means?.[1])}%. Przewaga {ev.edge ? "potwierdzona w historii" : "niepotwierdzona"}.</p>}
        {ev.kind === "wrażliwość" && ev.table && <p>Wynik oczekiwany przy założonej szansie powodzenia: {ev.table.map((r) => `${r.p}% → ${num(r.ev, 1)}%`).join(", ")}. Próg opłacalności: szansa co najmniej {num(ev.break_even_p, 0)}%.</p>}
        <p className="text-xs text-neutral-500">{ev.note}</p>
        {a.alternatives && <p>{a.alternatives.positive_total ? `Spółek z pozytywnym statusem dziś: ${a.alternatives.positive_total}; z lepszym stosunkiem zysku do ryzyka niż ta: ${a.alternatives.better_candidates}.` : "Żadna spółka z listy nie ma dziś pozytywnego statusu."}</p>}
      </A>
      <A n={4}>
        {rr.gain != null && rr.loss != null ? <p>Do celu ok. +{num(rr.gain, 0)}%, do poziomu podważenia ok. −{num(rr.loss, 0)}% (stosunek {num(rr.ratio)}). Najgorszy przypadek z historii: {num(rr.tail, 0)}%; największa luka na otwarciu: {num(rr.gap_max, 1)}%.{rr.asymmetric ? " Ryzyko skrajne jest nieproporcjonalne do możliwego zysku." : ""}</p> : <p>Bez zakresu nie da się policzyć stosunku zysku do straty. Najgorszy przypadek z historii: {num(rr.tail, 0)}%.</p>}
        <Exposure a={a} />
      </A>
      <A n={5}>
        <ul className="list-disc pl-5">{a.exit.rules.map((r, i) => <li key={i}>{r}</li>)}</ul>
        <p className="font-medium text-neutral-200">Kontrargumenty</p>
        <ul className="list-disc pl-5">{a.contra.map((c, i) => <li key={i}>{c}</li>)}</ul>
        {a.critique && <p><b>Niezależna krytyka ({a.critique.source}):</b> {a.critique.text}</p>}
      </A>
      <A n={6}><p>{a.alternatives?.cash}</p><p>{a.conditions.join(" ")}</p></A>
      <Link href={`/wykres/?t=${encodeURIComponent(a.ticker)}`} className="text-sky-400 underline">Panel spółki z wykresem i dokumentami →</Link>
    </dl>
  );
}

export default function SignalsPage() {
  const { data } = useJson<Doc>("decisions.json");
  const [mode, setMode] = useState<(typeof MODES)[number]>("Krótki termin");
  const [filter, setFilter] = useState("Wszystkie");
  const [open, setOpen] = useState("");
  if (!data?.items?.length) return <Page title="Sygnały"><Card><NoData what="oceny pojawią się po pierwszym przeliczeniu zmienności przez agenta" /></Card></Page>;
  const st = (a: Item) => (mode === "Krótki termin" ? a.trading.status : a.investing.status);
  const statuses = ["Wszystkie", "okazja warunkowa", "obserwuj", "neutralnie", "unikaj", "brak danych"] as const;
  const positive = data.items.filter((a) => st(a) === "okazja warunkowa");
  const shown = data.items.filter((a) => filter === "Wszystkie" ? st(a) !== "neutralnie" && st(a) !== "brak danych" : st(a) === filter);
  const p = data.performance;
  return (
    <Page title="Sygnały">
      <div className={`rounded-xl border p-4 ${positive.length ? "border-sky-800 bg-sky-950/30" : "border-neutral-700 bg-neutral-900"}`}>
        <p className="text-lg font-semibold">{positive.length ? `Warunkowe okazje do samodzielnego sprawdzenia: ${positive.map((a) => a.ticker).join(", ")}` : "Dzisiaj nie znaleziono wystarczającej przewagi. Zachowaj kapitał."}</p>
        <p className="mt-1 text-sm text-neutral-400">Aplikacja nie szuka powodu do inwestowania – sprawdza, czy jest wystarczająco dobry. Brak działania to pełnoprawny wynik. {data.disclaimer} Stan na {plTime(data.updated)}.</p>
      </div>
      <div className="flex flex-wrap items-center gap-3"><Pills items={MODES} value={mode} on={setMode} /><Pills items={statuses} value={filter as (typeof statuses)[number]} on={setFilter} /></div>
      <p className="text-xs text-neutral-500">{mode === "Krótki termin" ? "Krótki termin: zakres cen, płynność, wydarzenia, koszty, horyzont do 60 sesji." : "Inwestowanie: wycena i jakość biznesu, horyzont w latach. Oceniane osobno – nieudany scenariusz krótkoterminowy nie staje się przez to inwestycją."} {filter === "Wszystkie" && "Widok domyślny pomija spółki neutralne i bez danych."}</p>

      {shown.length ? shown.map((a) => (
        <Card key={a.ticker}>
          <button onClick={() => setOpen(open === a.ticker ? "" : a.ticker)} aria-expanded={open === a.ticker} className="flex w-full flex-wrap items-center gap-2 text-left">
            <Badge kind={KIND[st(a)] || "neutral"}>{st(a)}</Badge>
            <span className="font-semibold">{a.name} ({a.ticker})</span>
            <span className="tabular-nums text-neutral-300">{num(a.price)} {a.currency}</span>
            <span className="text-xs text-neutral-500">{a.sector} · ważne do {a.valid_until}</span>
            <span className="ml-auto text-xs text-sky-400">{open === a.ticker ? "zwiń" : "siedem pytań"}</span>
          </button>
          <p className="mt-2 text-sm text-neutral-300">{(mode === "Krótki termin" ? a.trading.why : a.investing.why)[0]}</p>
          {open === a.ticker && <Detail a={a} mode={mode} q={data.questions} />}
        </Card>
      )) : <Card><NoData what="żadna spółka nie ma tego statusu" /></Card>}

      <Card title="Czy temu modelowi można ufać?">
        <div className="space-y-2 text-sm">
          {p.suspended && <p className="rounded-lg border border-red-800 bg-red-950/40 p-3">Model jest wstrzymany i nie wydaje pozytywnych sygnałów.</p>}
          <p>Model „{data.model}”. Zamknięte sygnały pozytywne: {p.closed}, otwarte: {p.open}. {p.closed ? `Cel osiągnęło ${p.hits} (${num(p.hit_rate, 0)}%, przedział 95%: ${i95(p.hit_interval95)}); w chwili sygnału historia wskazywała średnio ${num(p.expected_rate, 0)}%. Średni wynik po kosztach ${num(p.ret_mean)}%, najgorszy ${num(p.ret_worst)}%.` : ""} Dni bez żadnej okazji: {p.no_action_days} z {p.days}.</p>
          <p className="text-neutral-400">{p.note}</p>
          {data.journal.signals.length > 0 && (
            <div className="overflow-x-auto"><table className="w-full min-w-[34rem] text-right text-xs tabular-nums">
              <thead className="text-neutral-500"><tr><th className="text-left font-normal">Sygnał</th><th className="font-normal">Cena</th><th className="font-normal">Cel</th><th className="font-normal">Podważenie</th><th className="font-normal">Historia wskazywała</th><th className="font-normal">Wynik</th></tr></thead>
              <tbody>{data.journal.signals.map((s) => (
                <tr key={s.id} className="border-t border-neutral-800"><td className="py-1 text-left">{s.time.slice(0, 10)} {s.ticker}</td><td>{num(s.price)}</td><td>{num(s.target)}</td><td>{num(s.invalidation)}</td><td>{s.expected_rate == null ? "—" : `${num(s.expected_rate, 0)}%`}</td><td>{s.outcome ? `${s.outcome.kind}: ${num(s.outcome.ret, 1)}%` : "otwarty"}</td></tr>
              ))}</tbody>
            </table></div>
          )}
          <p className="text-xs text-neutral-500">Dziennik zapisuje każdy sygnał, także nieudane, oraz dni bez działania. Wynik jest liczony z ceny w chwili sygnału i z założonym kosztem, nie z Twoich transakcji.</p>
        </div>
      </Card>
    </Page>
  );
}
