"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { Badge, Card, Details, NoData, Page, Src } from "@/components/ui";
import { big, num, pct, plTime } from "@/lib/data";
import { mos, useRadar, type Radar, type ReactionSide, type Statement } from "@/lib/radar";

const TABS = ["Wypowiedzi", "Osoby", "Powiązania", "Deklaracje", "Źródła"] as const;
const DIR: Record<string, string> = { wzrost: "text-emerald-400", pozytywny: "text-emerald-400", spadek: "text-red-400", negatywny: "text-red-400" };
const WINDOWS = ["5 min", "15 min", "1 h", "1 dzień", "1 tydzień"];

function Layer({ title, items, cls }: { title: string; items: string[]; cls: string }) {
  if (!items.length) return null;
  return <div><div className={`text-xs font-semibold ${cls}`}>{title}</div><ul className="list-disc pl-5">{items.map((x, i) => <li key={i}>{x}</li>)}</ul></div>;
}

function ReactionTable({ s }: { s: Statement }) {
  const p = s.reakcja?.pomiar;
  if (!s.reakcja) return null;
  if (!p) return <p className="text-xs text-neutral-400">Reakcja rynku ({s.reakcja.ticker}): pomiar w toku.</p>;
  const cell = (side?: ReactionSide, w?: string) => {
    const v = side && w ? (side[w] as { zmiana_proc?: number } | undefined)?.zmiana_proc : undefined;
    return <td className={`text-center ${v == null ? "text-neutral-600" : v > 0 ? "text-emerald-400" : "text-red-400"}`}>{v == null ? "…" : pct(v, 2)}</td>;
  };
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs tabular-nums">
        <thead className="text-neutral-400"><tr><th className="text-left">Po publikacji</th>{WINDOWS.map((w) => <th key={w}>{w}</th>)}</tr></thead>
        <tbody>
          <tr><td>{p.spolka?.ticker} (spółka)</td>{WINDOWS.map((w) => cell(p.spolka, w))}</tr>
          <tr><td>{p.sektor?.ticker} (sektor)</td>{WINDOWS.map((w) => cell(p.sektor, w))}</tr>
          <tr><td>SPY (rynek)</td>{WINDOWS.map((w) => cell(p.rynek, w))}</tr>
          <tr className="font-semibold"><td>Spółka − rynek</td>{WINDOWS.map((w) => {
            const v = p.nadwyzka_vs_rynek?.[w];
            return <td key={w} className={`text-center ${v == null ? "text-neutral-600" : v > 0 ? "text-emerald-400" : "text-red-400"}`}>{v == null ? "…" : pct(v, 2)}</td>;
          })}</tr>
        </tbody>
      </table>
      <p className="mt-1 text-[11px] text-neutral-500">
        Cena przed publikacją: {num(p.spolka?.przed as number | undefined)} USD
        {s.reakcja.spread_w_chwili_wykrycia?.spread_proc != null && ` · spread w chwili wykrycia: ${num(s.reakcja.spread_w_chwili_wykrycia.spread_proc, 3)}%`}.
        {" "}{p.uwaga}
      </p>
    </div>
  );
}

function StatementCard({ s }: { s: Statement }) {
  const a = s.analiza;
  return (
    <Card title={`${a.kto}`} right={<span className="shrink-0 text-xs text-neutral-400">{plTime(s.published)}</span>}>
      <div className="mb-2 flex flex-wrap gap-1.5">
        <Badge>{a.stanowisko}</Badge>
        <Badge kind={s.official ? "ok" : "warn"}>{s.official ? "źródło oficjalne" : "agregator – niezweryfikowane"}</Badge>
        {!a.pelna_tresc && <Badge kind="warn">tylko nagłówek</Badge>}
        <Badge kind={a.wartosc_czy_nastroje === "wartość firmy" ? "ok" : "neutral"}>{a.wartosc_czy_nastroje}</Badge>
        {a.istotna ? <Badge kind="bad">istotna · {a.pewnosc}%</Badge> : <Badge>mało istotna</Badge>}
        {a.spolki.map((t) => <Badge key={t}>{t}</Badge>)}
      </div>
      <p className="text-xs text-neutral-400">{a.kiedy_i_gdzie} · <a href={s.url} target="_blank" rel="noreferrer" className="underline">{s.source}</a></p>
      <p className="mt-2 text-sm"><b>Co nowego:</b> {a.nowa_informacja}</p>
      <p className="mt-1 text-sm text-neutral-300"><b>Co powiedział:</b> {a.co_powiedzial}</p>
      {a.cytaty.map((c, i) => (
        <blockquote key={i} className="mt-2 border-l-2 border-sky-600 pl-3 text-sm">
          <p className="italic">„{c.oryginal}”</p><p className="text-neutral-400">→ {c.tlumaczenie}</p>
        </blockquote>
      ))}
      {!!a.cytaty_odrzucone && <p className="mt-1 text-[11px] text-amber-400">Odrzucono {a.cytaty_odrzucone} cytat(y) niezgodne z tekstem źródła.</p>}
      <div className="mt-2 grid grid-cols-2 gap-2 text-sm">
        <div><div className="text-xs text-neutral-400">Cena krótkoterminowo</div><div className={DIR[a.wplyw_cena_krotko.kierunek] || "text-amber-300"}>{a.wplyw_cena_krotko.kierunek}</div></div>
        <div><div className="text-xs text-neutral-400">Wartość długoterminowo</div><div className={DIR[a.wplyw_wartosc_dlugo.kierunek] || "text-amber-300"}>{a.wplyw_wartosc_dlugo.kierunek}</div></div>
      </div>
      <Details summary="Pełna analiza (13 punktów)">
        <p><b>Kontekst:</b> {a.kontekst}</p>
        <p><b>Zmienia wcześniejsze deklaracje?</b> {a.zmiana_deklaracji.czy} – {a.zmiana_deklaracji.wyjasnienie}</p>
        <p><b>Dane czy obietnice?</b> {a.dane_czy_obietnice}</p>
        <p><b>Wpływ na cenę:</b> {a.wplyw_cena_krotko.uzasadnienie}</p>
        <p><b>Wpływ na wartość:</b> {a.wplyw_wartosc_dlugo.uzasadnienie}</p>
        <p><b>Argumenty przeciwne:</b> {a.argumenty_przeciwne}</p>
        {a.do_potwierdzenia.length > 0 && <div><b>Do potwierdzenia:</b><ul className="list-disc pl-5 text-amber-300">{a.do_potwierdzenia.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
        <div className="space-y-2 rounded-lg bg-neutral-800 p-3">
          <Layer title="FAKTY" items={a.warstwy.fakty} cls="text-emerald-400" />
          <Layer title="DEKLARACJE ZARZĄDU" items={a.warstwy.deklaracje_zarzadu} cls="text-sky-400" />
          <Layer title="OPINIE" items={a.warstwy.opinie} cls="text-amber-400" />
          <Layer title="INTERPRETACJA AI" items={a.warstwy.interpretacja_ai} cls="text-fuchsia-400" />
        </div>
      </Details>
      {s.reakcja && <Details summary="Reakcja rynku"><ReactionTable s={s} /></Details>}
      {s.wycena ? (
        <Details summary="Propozycja aktualizacji wyceny">
          <p>{num(s.wycena.poprzednia_wycena)} → <b>{num(s.wycena.nowa_wycena)} USD/akcję</b> · cena {num(s.wycena.cena_rynkowa)} · margines bezpieczeństwa {mos(s.wycena.margines_bezpieczenstwa)} · niepewność: {s.wycena.niepewnosc}</p>
          <ul className="list-disc pl-5">{s.wycena.zmiany.map((z, i) => <li key={i}>{z.opis}: {z.parametr === "revenue" || z.parametr === "cash" || z.parametr === "debt" ? `${big(z.bylo)} → ${big(z.jest)}` : `${num(z.bylo, 3)} → ${num(z.jest, 3)}`} – {z.uzasadnienie}</li>)}</ul>
          <p className="text-xs text-neutral-400">Przyczyna: {s.wycena.przyczyna}. {s.wycena.status}. <Link className="text-sky-400" href={`/wycena/?t=${s.wycena.ticker}`}>Rozważ w module wyceny →</Link></p>
        </Details>
      ) : a.propozycja_wyceny.odrzucono ? <p className="mt-2 text-[11px] text-neutral-500">Wycena bez zmian: {a.propozycja_wyceny.odrzucono}</p> : null}
      {!!s.inne_zrodla?.length && (
        <Details summary={`Ta sama historia w innych źródłach (${s.inne_zrodla.length})`}>
          <ul className="list-disc pl-5">{s.inne_zrodla.map((o, i) => <li key={i}><a className="underline" href={o.url} target="_blank" rel="noreferrer">{o.zrodlo}</a>: {o.tytul}</li>)}</ul>
        </Details>
      )}
    </Card>
  );
}

function Statements({ r }: { r: Radar }) {
  const [onlyImportant, setOnly] = useState(true);
  const [tick, setTick] = useState("Wszystkie");
  const tickers = useMemo(() => Array.from(new Set(r.statements.flatMap((s) => s.analiza.spolki))), [r]);
  const list = r.statements.filter((s) => (!onlyImportant || s.analiza.istotna) && (tick === "Wszystkie" || s.analiza.spolki.includes(tick)));
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        {["Wszystkie", ...tickers].map((t) => <button key={t} onClick={() => setTick(t)} className={`rounded-full px-3 py-1 text-sm ${tick === t ? "bg-sky-600" : "bg-neutral-800"}`}>{t}</button>)}
        <label className="ml-auto flex items-center gap-1 text-xs text-neutral-400"><input type="checkbox" className="w-auto" checked={onlyImportant} onChange={(e) => setOnly(e.target.checked)} />tylko istotne</label>
      </div>
      {list.length ? list.map((s) => <StatementCard key={s.id} s={s} />) : <Card><NoData what="brak wypowiedzi spełniających kryteria" /></Card>}
      {r.pending_titles.length > 0 && <p className="text-xs text-neutral-500">{r.pending_titles.length} kandydatów czeka na analizę (dzienny limit kosztów).</p>}
    </>
  );
}

function People({ r }: { r: Radar }) {
  const groups = Array.from(new Set(r.people.map((p) => p.type)));
  return (
    <>
      {groups.map((g) => (
        <Card key={g} title={g[0].toUpperCase() + g.slice(1)}>
          <ul className="divide-y divide-neutral-800">
            {r.people.filter((p) => p.type === g).map((p) => (
              <li key={p.name} className="py-2 text-sm">
                <div className="flex justify-between gap-2"><b>{p.name}</b><span className="text-xs text-neutral-400">{p.wypowiedzi} wypowiedzi · {p.deklaracje} deklaracji</span></div>
                <div className="text-xs text-neutral-400">{p.role} · {p.org} · {p.zrodlo === "SEC Form 4" ? `stanowisko z SEC Form 4 (${p.zweryfikowano})` : p.zweryfikowano ? `zweryfikowano ${p.zweryfikowano}` : "stanowisko z listy startowej – niezweryfikowane automatycznie"}</div>
                {Object.keys(p.statusy).length > 0 && <div className="mt-1 flex flex-wrap gap-1">{Object.entries(p.statusy).map(([k, v]) => <Badge key={k} kind={k === "spełniona" ? "ok" : k === "niespełniona" ? "bad" : "neutral"}>{k}: {v}</Badge>)}</div>}
                {p.sygnaly.map((x, i) => <p key={i} className="mt-1 text-xs text-red-300">⚠️ {x}</p>)}
                {p.transakcje.length > 0 && (
                  <Details summary={`Transakcje na akcjach (${p.transakcje.length})`}>
                    <ul className="text-xs">{p.transakcje.map((t, i) => <li key={i}><a className="underline" href={t.url} target="_blank" rel="noreferrer">{t.data}</a> {t.opis} {big(t.akcje)} szt. po {num(t.cena)} {t.plan_10b5_1 ? <Badge>plan 10b5-1</Badge> : <Badge kind="warn">poza planem</Badge>}</li>)}</ul>
                  </Details>
                )}
              </li>
            ))}
          </ul>
        </Card>
      ))}
      <Card title="Monitorowane funkcje (bez stałych nazwisk)">
        <ul className="list-disc pl-5 text-sm">{r.roles.map((x) => <li key={x.role}>{x.role}</li>)}</ul>
        <Src>Osoby na tych stanowiskach się zmieniają, więc radar szuka wypowiedzi po funkcji.</Src>
      </Card>
    </>
  );
}

const REL_COLOR: Record<string, string> = { konkurent: "#f87171", dostawca: "#fbbf24", klient: "#34d399", partner: "#38bdf8", inwestor: "#a78bfa", akcjonariusz: "#a78bfa", regulator: "#f472b6", inne: "#a3a3a3" };

function Relations({ r }: { r: Radar }) {
  const entries = Object.values(r.relations);
  if (!entries.length) return <Card><NoData what="mapa powiązań (budowana z dokumentów SEC raz w miesiącu)" /></Card>;
  return (
    <>
      {entries.map((m) => {
        const nodes = m.relacje.slice(0, 16);
        return (
          <Card key={m.ticker} title={`Mapa powiązań: ${m.ticker}`}>
            <svg viewBox="-160 -130 320 260" className="mx-auto w-full max-w-md">
              {nodes.map((n, i) => {
                const ang = (i / nodes.length) * Math.PI * 2, x = Math.cos(ang) * 110, y = Math.sin(ang) * 95;
                return (
                  <g key={i}>
                    <line x1={0} y1={0} x2={x} y2={y} stroke={REL_COLOR[n.typ] || "#666"} strokeOpacity={n.dowod ? 0.9 : 0.35} strokeDasharray={n.dowod ? "" : "3 3"} />
                    <circle cx={x} cy={y} r={5} fill={REL_COLOR[n.typ] || "#666"} />
                    <text x={x} y={y + (y > 0 ? 15 : -9)} fontSize="8.5" fill="#d4d4d4" textAnchor="middle">{n.podmiot.slice(0, 22)}</text>
                  </g>
                );
              })}
              <circle cx={0} cy={0} r={22} fill="#0369a1" /><text x={0} y={4} fontSize="11" fill="white" textAnchor="middle" fontWeight="bold">{m.ticker}</text>
            </svg>
            <div className="mb-2 flex flex-wrap gap-2 text-[11px]">{Object.entries(REL_COLOR).slice(0, 7).map(([k, c]) => <span key={k} style={{ color: c }}>● {k}</span>)}</div>
            <Details summary="Lista powiązań z dowodami">
              <ul className="space-y-2">{m.relacje.map((n, i) => (
                <li key={i}><b>{n.podmiot}</b> <span style={{ color: REL_COLOR[n.typ] }}>({n.typ})</span> {n.opis}
                  {n.dowod && <p className="text-xs italic text-neutral-400">„{n.dowod}”</p>}
                  <p className="text-[11px] text-neutral-500">{n.url ? <a className="underline" href={n.url} target="_blank" rel="noreferrer">{n.zrodlo}</a> : n.zrodlo}</p></li>
              ))}</ul>
            </Details>
            <Src>{m.status}. Linia ciągła: powiązanie potwierdzone cytatem z dokumentu SEC; przerywana: lista startowa lub dane Yahoo.</Src>
          </Card>
        );
      })}
    </>
  );
}

function Claims({ r }: { r: Radar }) {
  const kind = (s: string) => (s === "spełniona" ? "ok" : s === "niespełniona" ? "bad" : s === "częściowo" ? "warn" : "neutral") as "ok" | "bad" | "warn" | "neutral";
  return (
    <>
      <Card title="Rejestr deklaracji zarządów">
        {r.claims.length ? (
          <ul className="divide-y divide-neutral-800">
            {[...r.claims].reverse().map((c) => (
              <li key={c.id} className="py-2 text-sm">
                <div className="flex flex-wrap items-center gap-2"><b>{c.osoba}</b><Badge>{c.ticker}</Badge><Badge>{c.typ}</Badge><Badge kind={kind(c.status)}>{c.status}</Badge></div>
                <p>{c.tresc}</p>
                {c.cytat && <p className="text-xs italic text-neutral-400">„{c.cytat}”</p>}
                <p className="text-xs text-neutral-500">Powiedziano {c.data}{c.termin ? ` · do sprawdzenia ${c.termin}` : ""} · <a className="underline" href={c.zrodlo} target="_blank" rel="noreferrer">źródło</a></p>
                {c.ocena && <p className="text-xs text-neutral-300">Ocena: {c.ocena}</p>}
              </li>
            ))}
          </ul>
        ) : <NoData what="deklaracje pojawią się po analizie wypowiedzi z konkretnymi obietnicami" />}
      </Card>
      {Object.entries(r.facts).map(([t, f]) => (
        <Card key={t} title={`Fakty z raportów SEC: ${t}`}>
          {f.przychody?.length ? (
            <table className="w-full text-xs tabular-nums">
              <thead className="text-neutral-400"><tr><th className="text-left">Okres</th><th>Raport</th><th className="text-right">Przychody</th></tr></thead>
              <tbody>{f.przychody.slice(-8).map((x, i) => <tr key={i}><td>{x.start ? `${x.start} – ` : ""}{x.end}</td><td className="text-center">{x.form}</td><td className="text-right">{big(x.val)}</td></tr>)}</tbody>
            </table>
          ) : <NoData what="przychody w XBRL" />}
          <Src>Źródło: SEC EDGAR (XBRL) – oficjalne dane z raportów. Służą do rozliczania obietnic zarządu.</Src>
        </Card>
      ))}
    </>
  );
}

function Sources({ r }: { r: Radar }) {
  return (
    <Card title="Stan źródeł RADARU">
      <ul className="space-y-1 text-xs">
        {Object.entries(r.sources).map(([k, v]) => (
          <li key={k} className="border-b border-neutral-800 pb-1 last:border-0"><div className="text-sm">{k}</div>
            <div className={v.startsWith("OK") ? "text-emerald-400" : v.startsWith("Niedostępne") || v.startsWith("Błąd") ? "text-red-400" : "text-amber-300"}>{v}</div></li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-neutral-500">Korzystamy wyłącznie z legalnie dostępnych API i kanałów RSS. Cytaty są pokazywane tylko, gdy występują dosłownie w tekście źródła.</p>
    </Card>
  );
}

export default function RadarPage() {
  const { data: r, error } = useRadar();
  const [tab, setTab] = useState<(typeof TABS)[number]>("Wypowiedzi");
  return (
    <Page title="Radar wypowiedzi">
      <div className="flex gap-2 overflow-x-auto">
        {TABS.map((t) => <button key={t} onClick={() => setTab(t)} className={`shrink-0 rounded-full px-3 py-1 text-sm ${tab === t ? "bg-sky-600" : "bg-neutral-800"}`}>{t}</button>)}
        <Link href="/newsy/" className="shrink-0 rounded-full bg-neutral-800 px-3 py-1 text-sm">Wszystkie newsy</Link>
      </div>
      {!r ? <Card>{error ? <NoData what={`radar (${error})`} /> : <p className="text-sm text-neutral-400">Ładowanie…</p>}</Card> : (
        <>
          {tab === "Wypowiedzi" && <Statements r={r} />}
          {tab === "Osoby" && <People r={r} />}
          {tab === "Powiązania" && <Relations r={r} />}
          {tab === "Deklaracje" && <Claims r={r} />}
          {tab === "Źródła" && <Sources r={r} />}
        </>
      )}
      <p className="text-xs text-neutral-500">Słuchamy tego, co ludzie mówią, i sprawdzamy, czy ich działania i wyniki to potwierdzają. Analiza AI – nie rekomendacja.</p>
    </Page>
  );
}
