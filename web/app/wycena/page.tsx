"use client";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Card, Details, Page, Src } from "@/components/ui";
import { big, num, pct, plTime, useData, useStored } from "@/lib/data";
import { mos, useRadar, type Proposal } from "@/lib/radar";
import { DeviationTable, EvidenceList, PriceValueChart, VerdictBadge } from "@/components/value";
import { verdictFor } from "@/lib/verdict";
import { impliedGrowth, perShare, type Inputs, type Scenario } from "@/lib/valuation";

const DEFAULT_SCEN: Scenario[] = [
  { name: "Pesymistyczny", g1: 0.10, g2: 0.05, marginT: 0.15 },
  { name: "Bazowy", g1: 0.20, g2: 0.10, marginT: 0.25 },
  { name: "Optymistyczny", g1: 0.35, g2: 0.15, marginT: 0.35 },
];
const valueOk = (v: number) => (Number.isFinite(v) && v > 0 ? v : null);
const PRICE_VS_VALUE = [
  ["Optymistyczny wywiad prezesa", "możliwy wzrost", "niekoniecznie"],
  ["Podpisanie dużego kontraktu", "możliwy wzrost", "potencjalnie dodatni – zależy od marży i skali"],
  ["Koniec lock-upu (podaż akcji)", "możliwy spadek", "zwykle niewielki bezpośredni"],
  ["Wejście do indeksu (np. Nasdaq-100)", "możliwy wzrost", "zwykle niewielki bezpośredni"],
  ["Trwały wzrost marży", "możliwy wzrost", "dodatni"],
  ["Utrata przewagi technologicznej", "możliwy spadek", "ujemny"],
  ["Euforia medialna", "możliwy wzrost", "niekoniecznie"],
  ["Obniżka stóp procentowych", "możliwy wzrost", "może zwiększyć wycenę DCF (niższa stopa dyskontowa)"],
] as const;
const EMPTY: Inputs = { revenue: 0, marginNow: 0, shares: 0, cash: 0, debt: 0, price: 0, r: 0.10, tg: 0.03 };

function Field({ label, value, onChange, unit, scale = 1 }: { label: string; value: number; onChange: (v: number) => void; unit?: string; scale?: number }) {
  return (
    <label className="block text-xs text-neutral-400">{label}{unit && ` (${unit})`}
      <input type="number" inputMode="decimal" value={Number.isFinite(value) ? +(value / scale).toFixed(4) : ""}
        onChange={(e) => onChange(parseFloat(e.target.value) * scale || 0)} className="mt-1 text-sm text-neutral-100" />
    </label>
  );
}

function Valuation() {
  const { data } = useData();
  const params = useSearchParams();
  const companies = data?.companies || [];
  const [ticker, setTicker] = useState(params.get("t") || "ANT");
  const company = companies.find((c) => c.ticker === ticker);
  const [inp, setInp] = useStored<Inputs>(`wycena-in-${ticker}`, EMPTY);
  const [scen, setScen] = useStored<Scenario[]>(`wycena-sc-${ticker}`, DEFAULT_SCEN);

  // Wypełnij danymi z raportów, jeśli użytkownik nic jeszcze nie wpisał
  useEffect(() => {
    const f = company?.fundamentals;
    if (!f?.available || inp.revenue) return;
    setInp({
      ...EMPTY, revenue: f.revenue || 0, marginNow: f.fcf && f.revenue ? f.fcf / f.revenue : 0,
      shares: f.shares || 0, cash: f.cash || 0, debt: f.debt || 0, price: f.price || data?.quotes[ticker]?.price || 0,
    });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [company, ticker]);

  const { data: radar } = useRadar();
  const proposals = (radar?.statements || []).filter((s) => s.wycena?.ticker === ticker).map((s) => ({ s, p: s.wycena as Proposal }));
  const verdict = verdictFor(ticker, data, radar, valueOk(perShare(inp, scen[1])));
  const [applied, setApplied] = useState<string | null>(null);
  const apply = (id: string, p: Proposal) => {
    const ni = { ...inp }; const ns = scen.map((x) => ({ ...x }));
    for (const z of p.zmiany) {
      if (z.parametr in ni) (ni as Record<string, number>)[z.parametr] = z.jest;
      else if (["g1", "g2", "marginT"].includes(z.parametr)) (ns[1] as unknown as Record<string, number>)[z.parametr] = z.jest;
    }
    setInp(ni); setScen(ns); setApplied(id);
  };
  const set = (k: keyof Inputs) => (v: number) => setInp({ ...inp, [k]: v });
  const values = scen.map((s) => perShare(inp, s));
  const valid = values.every(Number.isFinite);
  const lo = Math.min(...values), hi = Math.max(...values), base = values[1];
  const implied = useMemo(() => (inp.price ? impliedGrowth(inp, scen[1].marginT) : null), [inp, scen]);
  const maxBar = Math.max(hi, inp.price) * 1.15;
  const posPct = (v: number) => `${Math.max(0, Math.min(100, (v / maxBar) * 100))}%`;

  return (
    <Page title="Wycena fundamentalna">
      <Card>
        <label className="text-xs text-neutral-400">Spółka
          <select value={ticker} onChange={(e) => setTicker(e.target.value)} className="mt-1">
            {companies.map((c) => <option key={c.ticker} value={c.ticker}>{c.name} ({c.ticker})</option>)}
            {!companies.length && <option value="ANT">Anthropic (ANT)</option>}
          </select>
        </label>
        {!company?.fundamentals?.available && (
          <p className="mt-2 text-sm text-amber-300">Brak zweryfikowanych danych finansowych. Wpisz je ręcznie z ostatniego raportu 10-Q/10-K lub prospektu (SEC EDGAR).</p>
        )}
      </Card>

      {valid && inp.price > 0 && (
        <Card title="Cena a wartość">
          <div className="grid grid-cols-2 gap-4">
            <div><div className="text-xs text-neutral-400">Cena rynkowa</div><div className="text-3xl font-bold tabular-nums">{num(inp.price)} USD</div></div>
            <div><div className="text-xs text-neutral-400">Wartość wewnętrzna (bazowa)</div><div className="text-3xl font-bold tabular-nums">{num(base)} USD</div></div>
            <div><div className="text-xs text-neutral-400">Przedział wartości</div><div className="text-lg tabular-nums">{num(lo)} – {num(hi)} USD</div></div>
            <div><div className="text-xs text-neutral-400">{inp.price > base ? "Premia ponad wartość" : "Margines bezpieczeństwa"}</div>
              <div className={`text-lg font-semibold tabular-nums ${inp.price > base ? "text-red-400" : "text-emerald-400"}`}>
                {pct(Math.abs(inp.price / base - 1) * 100, 0).replace("+", "")}</div></div>
          </div>
          <div className="mt-4 rounded-lg bg-neutral-800/60 p-3">
            <div className="flex items-center justify-between gap-2"><b className="text-sm">Wartość czy emocje?</b><VerdictBadge v={verdict.verdict} /></div>
            <p className="mt-1 text-sm">{verdict.headline}</p>
            <p className="text-xs text-neutral-400">{verdict.explanation}</p>
            <EvidenceList v={verdict} />
          </div>
          <div className="mt-4"><PriceValueChart history={company?.history || []} value={base} lo={lo} hi={hi} price={inp.price} /></div>
          <div className="mt-1 flex gap-3 text-[11px] text-neutral-400"><span className="text-sky-400">━ cena (tygodniowo, Yahoo)</span><span className="text-emerald-400">╌ Twoja wartość bazowa</span><span className="text-amber-400">▒ przedział scenariuszy</span></div>
          <Details summary="Tabela: cena a wartość">
            <DeviationTable value={base} price={inp.price} />
            <p className="text-neutral-400">Przykład: jeśli cena spada z powodu chwilowej podaży akcji, a fundamenty się nie zmieniły – może pojawić się okazja. Jeśli spada, bo firma traci klientów i jej wartość też spadła – to nie okazja, tylko nowa rzeczywistość. Dlatego zawsze najpierw pytamy: co się zmieniło?</p>
          </Details>
          <div className="relative mt-6 h-3 rounded-full bg-neutral-800">
            <div className="absolute h-3 rounded-full bg-emerald-700" style={{ left: 0, width: posPct(lo) }} />
            <div className="absolute h-3 bg-amber-700" style={{ left: posPct(lo), width: `calc(${posPct(hi)} - ${posPct(lo)})` }} />
            <div className="absolute -top-5 -translate-x-1/2 text-xs" style={{ left: posPct(inp.price) }}>▼ cena</div>
            <div className="absolute -top-1 h-5 w-0.5 bg-white" style={{ left: posPct(inp.price) }} />
          </div>
          <div className="mt-2 flex justify-between text-[11px] text-neutral-500"><span>zielony: poniżej najniższej wyceny</span><span>żółty: przedział scenariuszy</span></div>
          {implied != null && (
            <p className="mt-4 rounded-lg bg-neutral-800 p-3 text-sm">
              <b>Reverse DCF – co musiałoby się wydarzyć?</b> Żeby cena {num(inp.price)} USD była racjonalna (przy marży FCF dochodzącej do {pct(scen[1].marginT * 100, 0).replace("+", "")} i stopie dyskontowej {pct(inp.r * 100, 0).replace("+", "")}),
              przychody musiałyby rosnąć ok. <b>{pct(implied * 100, 1).replace("+", "")} rocznie przez 10 lat</b>, czyli wzrosnąć ok. <b>{num(Math.pow(1 + implied, 10), 1)}×</b> (do {big(inp.revenue * Math.pow(1 + implied, 10))} USD).
              Zadaj sobie pytanie: czy to realistyczne?
            </p>
          )}
        </Card>
      )}

      <Card title="Dane wejściowe">
        <div className="grid grid-cols-2 gap-3">
          <Field label="Przychody 12 mies." unit="mln USD" value={inp.revenue} onChange={set("revenue")} scale={1e6} />
          <Field label="Obecna marża FCF" unit="%" value={inp.marginNow} onChange={set("marginNow")} scale={0.01} />
          <Field label="Liczba akcji" unit="mln" value={inp.shares} onChange={set("shares")} scale={1e6} />
          <Field label="Cena rynkowa" unit="USD" value={inp.price} onChange={set("price")} />
          <Field label="Gotówka" unit="mln USD" value={inp.cash} onChange={set("cash")} scale={1e6} />
          <Field label="Dług" unit="mln USD" value={inp.debt} onChange={set("debt")} scale={1e6} />
          <Field label="Stopa dyskontowa" unit="%" value={inp.r} onChange={set("r")} scale={0.01} />
          <Field label="Wzrost po 10 latach" unit="%" value={inp.tg} onChange={set("tg")} scale={0.01} />
        </div>
        <Src>Wstępnie wypełnione danymi z Yahoo Finance ({company?.fundamentals?.source ? "agregator" : "brak"}) – zweryfikuj w raporcie SEC. Zmiany zapisują się na tym urządzeniu.</Src>
      </Card>

      <Card title="Propozycje zmian z RADARU">
        {proposals.length ? proposals.slice(-5).reverse().map(({ s, p }) => (
          <div key={s.id} className="mb-3 border-b border-neutral-800 pb-3 text-sm last:border-0">
            <p className="text-xs text-neutral-400">{plTime(s.published)} · {s.analiza.kto} · <a className="underline" href={s.url} target="_blank" rel="noreferrer">{s.source}</a></p>
            <dl className="mt-1 grid grid-cols-2 gap-x-3 gap-y-1 tabular-nums">
              <dt className="text-neutral-400">Poprzednia wycena</dt><dd>{p.poprzednia_wycena != null ? `${num(p.poprzednia_wycena)} USD` : "—"}</dd>
              <dt className="text-neutral-400">Nowa szacowana</dt><dd><b>{p.nowa_wycena != null ? `${num(p.nowa_wycena)} USD` : "—"}</b></dd>
              <dt className="text-neutral-400">Cena rynkowa</dt><dd>{p.cena_rynkowa != null ? `${num(p.cena_rynkowa)} USD` : "—"}</dd>
              <dt className="text-neutral-400">Margines bezpieczeństwa</dt><dd>{mos(p.margines_bezpieczenstwa)}</dd>
              <dt className="text-neutral-400">Niepewność</dt><dd>{p.niepewnosc}</dd>
            </dl>
            <p className="mt-1"><b>Przyczyna:</b> {p.przyczyna}</p>
            <ul className="list-disc pl-5 text-xs">{p.zmiany.map((z, i) => <li key={i}>{z.opis}: {["revenue", "cash", "debt"].includes(z.parametr) ? `${big(z.bylo)} → ${big(z.jest)}` : `${num(z.bylo, 3)} → ${num(z.jest, 3)}`} – {z.uzasadnienie}</li>)}</ul>
            <button onClick={() => apply(s.id, p)} className="mt-2 rounded-lg bg-sky-700 px-3 py-1 text-xs">{applied === s.id ? "✓ Zastosowano w Twoim modelu" : "Zastosuj w moim modelu (scenariusz bazowy)"}</button>
          </div>
        )) : <p className="text-sm text-neutral-400">Brak propozycji. RADAR proponuje zmianę tylko, gdy wypowiedź zawiera nowe, konkretne dane – nie z powodu samego tonu.</p>}
        <Src>Propozycje liczone na modelu bazowym agenta; nigdy nie są stosowane automatycznie. Twój model mógł mieć inne założenia.</Src>
      </Card>

      <Card title="Scenariusze (Twoje założenia)">
        <div className="space-y-3">
          {scen.map((s, k) => (
            <div key={s.name}>
              <div className="mb-1 flex justify-between text-sm"><b>{s.name}</b><span className="tabular-nums">{Number.isFinite(values[k]) ? `${num(values[k])} USD/akcję` : "—"}</span></div>
              <div className="grid grid-cols-3 gap-2">
                <Field label="Wzrost lata 1–5" unit="%" value={s.g1} scale={0.01} onChange={(v) => setScen(scen.map((x, j) => j === k ? { ...x, g1: v } : x))} />
                <Field label="Wzrost lata 6–10" unit="%" value={s.g2} scale={0.01} onChange={(v) => setScen(scen.map((x, j) => j === k ? { ...x, g2: v } : x))} />
                <Field label="Docelowa marża FCF" unit="%" value={s.marginT} scale={0.01} onChange={(v) => setScen(scen.map((x, j) => j === k ? { ...x, marginT: v } : x))} />
              </div>
            </div>
          ))}
        </div>
        <button onClick={() => setScen(DEFAULT_SCEN)} className="mt-3 text-xs text-sky-400">Przywróć przykładowe założenia</button>
        <Details summary="Wrażliwość: stopa dyskontowa × wzrost (scenariusz bazowy)">
          {valid ? (
            <table className="w-full text-xs tabular-nums">
              <thead><tr><th className="text-left">r \ wzrost</th>{[-0.1, -0.05, 0, 0.05, 0.1].map((d) => <th key={d}>{pct((scen[1].g1 + d) * 100, 0).replace("+", "")}</th>)}</tr></thead>
              <tbody>{[0.08, 0.09, 0.1, 0.11, 0.12].map((r) => (
                <tr key={r}><td>{pct(r * 100, 0).replace("+", "")}</td>{[-0.1, -0.05, 0, 0.05, 0.1].map((d) => {
                  const v = perShare({ ...inp, r }, { ...scen[1], g1: scen[1].g1 + d, g2: scen[1].g2 + d / 2 });
                  return <td key={d} className={`text-center ${v >= inp.price ? "text-emerald-400" : "text-red-400"}`}>{num(v, 0)}</td>;
                })}</tr>
              ))}</tbody>
            </table>
          ) : <p>Uzupełnij dane wejściowe.</p>}
          <p className="text-neutral-400">Zielone: wycena ≥ cena rynkowa. Zobacz, jak bardzo wynik zależy od założeń – dlatego pokazujemy przedział, a nie jedną liczbę.</p>
        </Details>
        <Details summary="Ściąga: co wpływa na cenę, a co na wartość">
          <table className="w-full text-xs">
            <thead className="text-neutral-400"><tr><th className="text-left">Wydarzenie</th><th className="text-left">Cena akcji</th><th className="text-left">Wartość firmy</th></tr></thead>
            <tbody>{PRICE_VS_VALUE.map(([e, p, v]) => <tr key={e} className="border-t border-neutral-800"><td className="py-1 pr-2">{e}</td><td className="pr-2">{p}</td><td>{v}</td></tr>)}</tbody>
          </table>
          <p className="text-neutral-400">Świetny wywiad i +20% kursu nie oznacza, że firma stała się o 20% bardziej wartościowa. Wartość zmieniają przychody, marże, przepływy pieniężne, przewagi konkurencyjne i stopy procentowe.</p>
        </Details>
        <Details summary="Jak to liczymy?">
          <p>Model DCF: przychody rosną w dwóch fazach (lata 1–5 i 6–10), marża wolnych przepływów (FCF) zmienia się liniowo do docelowej. Przepływy dyskontujemy stopą r, po 10 latach dodajemy wartość końcową (wzrost wieczysty). Wartość akcji = (suma + gotówka − dług) / liczba akcji.</p>
          <p>Analogia: piekarnia warta jest tyle, ile gotówki wygeneruje w przyszłości – przeliczonej na dzisiejsze pieniądze. Złotówka za 10 lat jest warta mniej niż dziś.</p>
          <p className="text-amber-300">Ograniczenia: dla młodej spółki po IPO historia wyników jest krótka, a założenia na 10 lat są bardzo niepewne. Nie dodano wpływu rozwodnienia (wynagrodzenia w akcjach) – możesz go uwzględnić, zwiększając liczbę akcji.</p>
        </Details>
      </Card>
    </Page>
  );
}

export default function ValuationPage() {
  return <Suspense><Valuation /></Suspense>;
}
