"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import {
  AreaSeries, CandlestickSeries, ColorType, HistogramSeries, LineSeries, PriceScaleMode, createChart, createSeriesMarkers,
  type IPriceLine, type ISeriesApi, type SeriesType, type Time,
} from "lightweight-charts";
import { Badge, Card, NoData, Page, Src } from "@/components/ui";
import { Pills } from "@/components/fields";
import { useLive } from "@/components/live";
import { useSpeech } from "@/components/morning";
import { BASE, big, num, pct, plTime, tone, useData, useStored, type Data } from "@/lib/data";
import { useRadar, type Radar } from "@/lib/radar";
import { perShare, type Inputs, type Scenario } from "@/lib/valuation";
import type { Portfolio } from "@/lib/tools";
import {
  DAILY, INTRADAY, aggregate, companyEvents, dayOf, isIntraday, rangeStats, toBars, usSession,
  type Bar, type ChartEvent, type Interval, type RawCandle,
} from "@/lib/chart";

type ChartDoc = { ticker: string; name: string; currency: string; source: string; updated?: string; candles: RawCandle[] };
type Line = { price: number; title: string; color: string; dashed: boolean };
type Marked = ChartEvent & { n: number; time: Bar["t"] };
type Visible = { from?: string; to?: string; nonce: number };
type View = { interval: Interval; range: string; kind: "Linia" | "Świece"; scale: "Cena" | "Procent" | "Log" };
const RANGE_DAYS: Record<string, number> = { "1D": 1, "5D": 5, "1M": 31, "3M": 92, "6M": 183, YTD: -1, "1R": 366, "3L": 1096, "5L": 1827, MAX: 0 };
const COLORS = ["#fbbf24", "#34d399", "#c084fc", "#f472b6"];
// Nazwa pliku wykresu tak, jak zapisuje ją agent (znaki spoza liter, cyfr, kropki i myślnika zamienia na "_").
const chartUrl = (ticker: string) => `${BASE}/data/charts/${ticker.replace(/[^A-Za-z0-9.-]/g, "_")}.json`;
const TABS = ["Notowania", "Przegląd", "Fakty", "Wartość", "Zarząd", "Kalendarz", "Moja pozycja", "Charlie"] as const;

// Wykres pokazuje czas UTC, więc słupki śróddzienne przesuwamy o strefę przeglądarki (czas polski u użytkownika w Polsce).
const disp = (t: Bar["t"]) => (typeof t === "number" ? t - new Date(t * 1000).getTimezoneOffset() * 60 : t) as Time;

function Chart({ bars, kind, scale, compare, events, lines, livePrice, visible, onVisible }: {
  bars: Bar[]; kind: View["kind"]; scale: View["scale"]; compare: { name: string; color: string; bars: Bar[] }[];
  events: Marked[]; lines: Line[]; livePrice: number | null; visible: Visible; onVisible: (from: number, to: number) => void;
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const series = useRef<ISeriesApi<SeriesType> | null>(null);
  const liveLine = useRef<IPriceLine | null>(null);
  const cb = useRef(onVisible);
  const [full, setFull] = useState(false);
  useEffect(() => { cb.current = onVisible; });
  useEffect(() => {
    const f = () => setFull(document.fullscreenElement === wrap.current);
    document.addEventListener("fullscreenchange", f);
    return () => document.removeEventListener("fullscreenchange", f);
  }, []);

  useEffect(() => {
    if (!box.current || bars.length < 2) return;
    const intraday = typeof bars[0].t === "number";
    const chart = createChart(box.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#a3a3a3", attributionLogo: true },
      grid: { vertLines: { color: "#1c1c1c" }, horzLines: { color: "#1c1c1c" } },
      rightPriceScale: { borderColor: "#333", mode: compare.length || scale === "Procent" ? PriceScaleMode.Percentage : scale === "Log" ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal },
      timeScale: { borderColor: "#333", timeVisible: intraday, secondsVisible: false },
      localization: { locale: "pl-PL" },
    });
    const main = kind === "Świece"
      ? chart.addSeries(CandlestickSeries, { upColor: "#34d399", downColor: "#f87171", borderVisible: false, wickUpColor: "#34d399", wickDownColor: "#f87171" })
      : chart.addSeries(AreaSeries, { lineColor: "#38bdf8", topColor: "rgba(56,189,248,0.28)", bottomColor: "rgba(56,189,248,0.02)", lineWidth: 2 });
    if (kind === "Świece") main.setData(bars.map((b) => ({ time: disp(b.t), open: b.o, high: b.h, low: b.l, close: b.c })));
    else main.setData(bars.map((b) => ({ time: disp(b.t), value: b.c })));
    main.priceScale().applyOptions({ scaleMargins: { top: 0.08, bottom: 0.2 } });
    if (!compare.length) {
      const vol = chart.addSeries(HistogramSeries, { priceFormat: { type: "volume" }, priceScaleId: "vol", lastValueVisible: false, priceLineVisible: false });
      chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.86, bottom: 0 } });
      vol.setData(bars.map((b) => ({ time: disp(b.t), value: b.v, color: b.c >= b.o ? "#34d39944" : "#f8717144" })));
    }
    compare.forEach((c) => {
      const s = chart.addSeries(LineSeries, { color: c.color, lineWidth: 2, priceLineVisible: false, title: c.name });
      s.setData(c.bars.map((b) => ({ time: disp(b.t), value: b.c })));
    });
    lines.forEach((l) => main.createPriceLine({ price: l.price, color: l.color, lineStyle: l.dashed ? 2 : 0, lineWidth: 1, axisLabelVisible: true, title: l.title }));
    if (events.length) createSeriesMarkers(main, events.map((e) => ({ time: disp(e.time), position: "aboveBar" as const, shape: "circle" as const, color: "#fbbf24", text: String(e.n) })));

    const n = bars.length;
    const idx = (d: string, end: boolean) => { const i = bars.findIndex((b) => dayOf(b.t) >= d); return i < 0 ? n - 1 : end && dayOf(bars[i].t) > d ? Math.max(0, i - 1) : i; };
    if (visible.from || visible.to) chart.timeScale().setVisibleLogicalRange({ from: visible.from ? idx(visible.from, false) : 0, to: (visible.to ? idx(visible.to, true) : n - 1) + 1 });
    else chart.timeScale().fitContent();
    const report = () => { const r = chart.timeScale().getVisibleLogicalRange(); if (r) cb.current(Math.max(0, Math.ceil(r.from)), Math.min(n - 1, Math.floor(r.to))); };
    chart.timeScale().subscribeVisibleLogicalRangeChange(report);
    report();
    series.current = main;
    liveLine.current = null;
    return () => { series.current = null; chart.remove(); };
  }, [bars, kind, scale, compare, events, lines, visible]);

  useEffect(() => {
    const s = series.current;
    if (!s || livePrice == null) return;
    if (liveLine.current) liveLine.current.applyOptions({ price: livePrice });
    else liveLine.current = s.createPriceLine({ price: livePrice, color: "#f5f5f5", lineStyle: 0, lineWidth: 1, axisLabelVisible: true, title: "na żywo" });
  }, [livePrice, bars, kind, scale, compare, events, lines, visible]);

  return (
    <div ref={wrap} className="relative bg-neutral-950">
      <div ref={box} style={{ height: full ? "100vh" : 420 }} className="w-full" />
      <button onClick={() => (full ? document.exitFullscreen() : wrap.current?.requestFullscreen?.())}
        className="absolute left-2 top-2 z-10 rounded-md bg-neutral-800/80 px-2 py-1 text-xs">{full ? "zamknij ✕" : "pełny ekran ⛶"}</button>
    </div>
  );
}

function useOverlay(ticker: string) {
  const [o, setO] = useState<{ values: number[]; avg: number | null }>({ values: [], avg: null });
  useEffect(() => {
    let values: number[] = [], avg: number | null = null;
    try {
      const i = JSON.parse(localStorage.getItem(`wycena-in-${ticker}`) || "null") as Inputs | null;
      const s = JSON.parse(localStorage.getItem(`wycena-sc-${ticker}`) || "null") as Scenario[] | null;
      if (i && s?.length === 3) values = s.map((x) => perShare(i, x)).filter((v) => Number.isFinite(v) && v > 0);
      const p = JSON.parse(localStorage.getItem("portfel") || "null") as Portfolio | null;
      const pos = p?.positions?.find((x) => x.ticker === ticker && x.qty > 0);
      if (pos?.avg) avg = pos.avg;
    } catch {}
    setO({ values, avg });
  }, [ticker]);
  return o;
}

function Inner() {
  const params = useSearchParams();
  const { data } = useData();
  const { data: radar } = useRadar();
  const { live } = useLive();
  const speech = useSpeech();
  const rows = useMemo(() => data?.world?.rows || [], [data]);
  const [ticker, setTicker] = useState("");
  const [tab, setTab] = useState<(typeof TABS)[number]>("Notowania");
  const [view, setView] = useStored<View>("wykres-widok", { interval: "1D", range: "6M", kind: "Linia", scale: "Cena" });
  const [daily, setDaily] = useState<ChartDoc | null>(null);
  const [intra, setIntra] = useState<{ key: string; bars: Bar[]; source: string } | null>(null);
  const [err, setErr] = useState("");
  const [custom, setCustom] = useState<{ from: string; to: string }>({ from: params.get("od") || "", to: params.get("do") || "" });
  const [nonce, setNonce] = useState(0);
  const [vis, setVis] = useState("");
  const [cmp, setCmp] = useState<string[]>([]);
  const [cmpDocs, setCmpDocs] = useState<Record<string, ChartDoc>>({});
  const [explain, setExplain] = useState<{ busy: boolean; text: string }>({ busy: false, text: "" });
  const [ask, setAsk] = useState<{ q: string; busy: boolean; text: string }>({ q: "", busy: false, text: "" });
  const t = ticker || params.get("t") || rows.find((r) => !r.type)?.ticker || "";
  const intraday = isIntraday(view.interval);
  const overlay = useOverlay(t);

  useEffect(() => {
    if (!t) return;
    let alive = true;
    setDaily(null); setExplain({ busy: false, text: "" });
    fetch(chartUrl(t), { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d) => { if (alive) setDaily(d); })
      .catch(() => { if (alive) setDaily({ ticker: t, name: t, currency: "", source: "", candles: [] }); });
    return () => { alive = false; };
  }, [t]);

  useEffect(() => {
    if (!t || !intraday) { setErr(""); return; }
    let alive = true;
    const key = `${t}|${view.interval}`;
    const load = () => fetch(`/api/bars?t=${encodeURIComponent(t)}&i=${view.interval}`, { cache: "no-store" })
      .then(async (r) => { const d = await r.json(); if (!r.ok) throw new Error(d.error || "błąd"); return d as ChartDoc; })
      .then((d) => { if (alive) { setIntra({ key, bars: toBars(d.candles), source: d.source }); setErr(d.candles.length < 2 ? "Brak zweryfikowanych danych dla tego interwału." : ""); } })
      .catch((e) => { if (alive) setErr(String(e).includes("Unexpected") || String(e).includes("Failed") ? "Interwały minutowe i godzinne działają tylko w panelu lokalnym (agent uruchomiony na Twoim komputerze)." : String(e.message || e)); });
    load();
    const id = setInterval(load, 60 * 1000);
    return () => { alive = false; clearInterval(id); };
  }, [t, view.interval, intraday]);

  useEffect(() => {
    cmp.filter((c) => !cmpDocs[c]).forEach((c) => fetch(chartUrl(c), { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject())).then((d) => setCmpDocs((m) => ({ ...m, [c]: d }))).catch(() => {}));
  }, [cmp, cmpDocs]);

  const shape = (c: RawCandle[]) => { const d = toBars(c); return view.interval === "1W" || view.interval === "1M" ? aggregate(d, view.interval) : d; };
  const bars = useMemo(() => (intraday ? (intra?.key === `${t}|${view.interval}` ? intra.bars : []) : daily ? shape(daily.candles) : []),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [daily, intra, intraday, view.interval, t]);
  const compare = useMemo(() => (intraday ? [] : cmp.filter((c) => cmpDocs[c]).map((c, i) => ({ name: c, color: COLORS[i % COLORS.length], bars: shape(cmpDocs[c].candles) }))),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [cmp, cmpDocs, intraday, view.interval]);
  const allEvents = useMemo(() => companyEvents(t, data, radar), [t, data, radar]);
  const events = useMemo<Marked[]>(() => {
    if (bars.length < 2) return [];
    const first = dayOf(bars[0].t), last = dayOf(bars[bars.length - 1].t);
    return allEvents.filter((e) => e.date.slice(0, 10) >= first && e.date.slice(0, 10) <= last).slice(-40).map((e, i) => {
      const d = e.date.slice(0, 10);
      let time = bars[0].t;
      for (const b of bars) { if (dayOf(b.t) > d) break; time = b.t; }
      return { ...e, n: i + 1, time };
    });
  }, [allEvents, bars]);
  const levels = useMemo(() => (data?.plan || []).filter((l) => l.ticker === t).map((l) => l.cena), [data, t]);
  const lines = useMemo<Line[]>(() => {
    if (compare.length || view.scale === "Procent") return [];
    const names = ["wycena: pesymistyczna", "wycena: bazowa", "wycena: optymistyczna"];
    return [
      ...levels.map((p) => ({ price: p, title: "Twój poziom kupna", color: "#22d3ee", dashed: true })),
      ...overlay.values.map((p, i) => ({ price: p, title: names[i] || "wycena", color: i === 1 ? "#a78bfa" : "#a78bfa99", dashed: i !== 1 })),
      ...(overlay.avg ? [{ price: overlay.avg, title: "Twoja średnia cena zakupu", color: "#f472b6", dashed: false }] : []),
    ];
  }, [levels, overlay, compare.length, view.scale]);
  const visible = useMemo<Visible>(() => {
    if (custom.from || custom.to) return { from: custom.from || undefined, to: custom.to || undefined, nonce };
    const days = RANGE_DAYS[view.range] ?? 183;
    if (!days) return { nonce };
    const d = new Date();
    if (days < 0) return { from: `${d.getFullYear()}-01-01`, nonce };
    d.setDate(d.getDate() - days);
    return { from: d.toISOString().slice(0, 10), nonce };
  }, [custom, view.range, nonce]);

  const [vf, vt] = vis.split("-").map(Number);
  const visBars = useMemo(() => (Number.isFinite(vf) && Number.isFinite(vt) ? bars.slice(vf, vt + 1) : []), [bars, vf, vt]);
  const stats = useMemo(() => rangeStats(visBars), [visBars]);
  const cmpStats = compare.map((c) => ({ name: c.name, color: c.color, s: stats ? rangeStats(c.bars.filter((b) => dayOf(b.t) >= stats.from && dayOf(b.t) <= stats.to)) : null }));
  const visEvents = stats ? events.filter((e) => e.date.slice(0, 10) >= stats.from && e.date.slice(0, 10) <= stats.to) : [];

  const row = rows.find((r) => r.ticker === t);
  const company = data?.companies?.find((c) => c.ticker === t);
  const f = company?.fundamentals;
  const livePrice = live?.tickers?.[t]?.price ?? null;
  const lastBar = daily?.candles?.length ? toBars(daily.candles.slice(-1))[0] : null;
  const price = livePrice ?? row?.price ?? lastBar?.c;
  const cur = daily?.currency || row?.currency || "";
  const session = usSession(data?.session);
  const usListed = cur === "USD";
  const ranges = intraday ? ["1D", "5D", "1M", "MAX"] : ["1M", "3M", "6M", "YTD", "1R", "3L", "5L", "MAX"];
  const set = (p: Partial<View>) => { setView({ ...view, ...p }); setCustom({ from: "", to: "" }); };

  const runExplain = () => {
    if (!stats) return;
    setExplain({ busy: true, text: "" });
    fetch("/api/explain", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ticker: t, from: stats.from, to: stats.to, stats: { ...stats, porownanie: cmpStats.map((c) => ({ nazwa: c.name, zmiana_proc: c.s?.pct })) } }) })
      .then(async (r) => { const d = await r.json(); setExplain({ busy: false, text: d.text || d.error || "Brak odpowiedzi." }); })
      .catch(() => setExplain({ busy: false, text: `Wyjaśnienie działa tylko w panelu lokalnym. W Telegramie napisz: /dlaczego ${t} od ${stats.from} do ${stats.to}` }));
  };
  const runAsk = () => {
    if (!ask.q.trim()) return;
    setAsk({ ...ask, busy: true, text: "" });
    fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question: `${ask.q} (pytanie dotyczy spółki ${t})` }) })
      .then(async (r) => { const d = await r.json(); setAsk((a) => ({ ...a, busy: false, text: d.text || d.error || "Brak odpowiedzi." })); })
      .catch(() => setAsk((a) => ({ ...a, busy: false, text: "Charlie w panelu działa tylko lokalnie. To samo pytanie możesz wysłać botowi w Telegramie." })));
  };

  return (
    <Page title="Spółka">
      <Card>
        <div className="flex flex-wrap items-center gap-3">
          <select value={t} onChange={(e) => { setTicker(e.target.value); setCmp([]); }} className="max-w-[58%]">
            {!row && t && <option value={t}>{t}</option>}
            {rows.map((r) => <option key={r.ticker} value={r.ticker}>{r.name} ({r.ticker})</option>)}
          </select>
          <span className="text-2xl tabular-nums">{num(price)} <span className="text-xs text-neutral-500">{cur}</span></span>
          {row && <span className={`tabular-nums ${tone(row.change_pct)}`}>{pct(row.change_pct, 2)}</span>}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
          <Badge kind={livePrice != null ? "ok" : "warn"}>{livePrice != null ? "cena na żywo (IEX)" : "dane opóźnione"}</Badge>
          {usListed ? <span className={session.cls}>● {session.label}</span> : <span className="text-neutral-500">giełda poza USA – godziny sesji lokalne</span>}
          {company && <Badge kind={company.identity.verified ? "ok" : "warn"}>{company.identity.verified ? "instrument zweryfikowany" : "instrument niezweryfikowany"}</Badge>}
        </div>
        <div className="mt-3"><Pills items={TABS} value={tab} on={setTab} /></div>
      </Card>

      {tab === "Notowania" && (
        <>
          <Card>
            <div className="mb-2 text-xs text-neutral-500">Interwał (jak gęste są punkty)</div>
            <div className="mb-3"><Pills items={[...INTRADAY, ...DAILY]} value={view.interval} on={(i) => set({ interval: i, range: isIntraday(i) ? "5D" : isIntraday(view.interval) ? "6M" : view.range })} /></div>
            <div className="mb-2 text-xs text-neutral-500">Zakres (jak długi okres)</div>
            <div className="mb-3"><Pills items={ranges} value={custom.from || custom.to ? "" : view.range} on={(r) => set({ range: r })} /></div>
            <div className="mb-3 flex flex-wrap items-end gap-2 text-xs text-neutral-400">
              <label>od <input type="date" value={custom.from} onChange={(e) => setCustom({ ...custom, from: e.target.value })} className="!w-auto" /></label>
              <label>do <input type="date" value={custom.to} onChange={(e) => setCustom({ ...custom, to: e.target.value })} className="!w-auto" /></label>
              <button onClick={() => { setCustom({ from: "", to: "" }); setNonce(nonce + 1); }} className="rounded-full bg-neutral-800 px-3 py-1 text-sm text-neutral-100">reset widoku</button>
            </div>
            <div className="mb-3 flex flex-wrap gap-2">
              <Pills items={["Linia", "Świece"] as const} value={view.kind} on={(k) => set({ kind: k })} />
              <Pills items={["Cena", "Procent", "Log"] as const} value={compare.length ? "Procent" : view.scale} on={(s) => set({ scale: s })} />
            </div>
            {bars.length >= 2 ? <Chart bars={bars} kind={view.kind} scale={view.scale} compare={compare} events={events} lines={lines} livePrice={intraday || compare.length ? null : livePrice} visible={visible} onVisible={(a, b) => setVis(`${a}-${b}`)} />
              : <NoData what={err || (daily ? `wykres ${t} pojawi się po najbliższym odświeżeniu przez agenta` : "ładuję wykres")} />}
            {err && bars.length >= 2 && <p className="mt-2 text-xs text-amber-400">{err}</p>}
            {!intraday && (
              <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
                <span className="text-neutral-500">Porównaj z:</span>
                {cmp.map((c, i) => <button key={c} onClick={() => setCmp(cmp.filter((x) => x !== c))} className="rounded-full px-2 py-1" style={{ background: COLORS[i % COLORS.length] + "33", color: COLORS[i % COLORS.length] }}>{c} ✕</button>)}
                {cmp.length < 4 && (
                  <select value="" onChange={(e) => e.target.value && setCmp([...cmp, e.target.value])} className="!w-auto">
                    <option value="">+ dodaj spółkę lub indeks</option>
                    {rows.filter((r) => r.ticker !== t && !cmp.includes(r.ticker)).map((r) => <option key={r.ticker} value={r.ticker}>{r.name} ({r.ticker})</option>)}
                  </select>
                )}
              </div>
            )}
            <Src>{intraday ? intra?.source : daily?.source}{daily?.updated && !intraday ? `, stan na ${plTime(daily.updated)}` : ""}. Powiększanie: dwa palce lub kółko myszy; przesuwanie: przeciągnij. Skalę ceny zmienisz, przeciągając oś po prawej. Punkty z numerami to udokumentowane wydarzenia. Brakujących notowań nie uzupełniamy. Wykres: TradingView Lightweight Charts.</Src>
          </Card>

          {stats && (
            <Card title="Widoczny okres" right={<Src>{stats.from} → {stats.to}</Src>}>
              <p className="mb-3 text-xs text-neutral-400">Ustaw na wykresie fragment, który chcesz zrozumieć (powiększ, przesuń albo wpisz daty) – liczby poniżej dotyczą tego, co widać.</p>
              <div className="grid grid-cols-2 gap-3 text-sm tabular-nums sm:grid-cols-3">
                <div><div className="text-xs text-neutral-500">Zmiana</div><span className={tone(stats.pct)}>{pct(stats.pct, 2)}</span> <span className="text-xs text-neutral-500">({num(stats.change)} {cur})</span></div>
                <div><div className="text-xs text-neutral-500">Największe obsunięcie</div><span className="text-red-400">{pct(stats.maxDrawdown, 1)}</span></div>
                <div><div className="text-xs text-neutral-500">Maksimum</div>{num(stats.max)}</div>
                <div><div className="text-xs text-neutral-500">Minimum</div>{num(stats.min)}</div>
                <div><div className="text-xs text-neutral-500">Wolumen</div>{big(stats.volume)}</div>
                <div><div className="text-xs text-neutral-500">Interwał</div>{view.interval}</div>
              </div>
              {cmpStats.length > 0 && (
                <ul className="mt-3 space-y-1 text-sm tabular-nums">
                  <li className="flex justify-between"><span className="text-sky-300">{t}</span><span className={tone(stats.pct)}>{pct(stats.pct, 1)}</span></li>
                  {cmpStats.map((c) => <li key={c.name} className="flex justify-between"><span style={{ color: c.color }}>{c.name}</span><span className={tone(c.s?.pct)}>{pct(c.s?.pct, 1)}</span></li>)}
                </ul>
              )}
              {cmpStats.length > 0 && <Src>Zwroty liczone od wspólnego początku widocznego okresu, w walutach lokalnych, bez dywidend. Porównanie pokazuje, czy rośnie spółka, branża czy cały rynek – nie dowodzi jakości zarządu.</Src>}
              <div className="mt-4 flex flex-wrap gap-2">
                <button onClick={runExplain} disabled={explain.busy} className="rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold disabled:opacity-50">{explain.busy ? "Analizuję…" : "Wyjaśnij ten wzrost lub spadek"}</button>
                {explain.text && speech.supported && <button onClick={() => (speech.playing ? speech.stop() : speech.play("x", explain.text))} className="rounded-lg border border-neutral-700 px-3 py-2 text-sm">{speech.playing ? "⏹ zatrzymaj" : "🎧 przeczytaj na głos"}</button>}
              </div>
              {explain.text && <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed">{explain.text}</p>}
              <div className="mt-4">
                <div className="text-xs text-neutral-500">Udokumentowane wydarzenia w tym okresie</div>
                {visEvents.length ? <EventList events={visEvents} /> : <p className="text-sm text-neutral-500">Brak zweryfikowanych danych: baza agenta nie ma wydarzeń z tego okresu (zbiera je od chwili uruchomienia).</p>}
              </div>
              <Src>Zbieżność w czasie nie dowodzi przyczyny. Wykres pomaga zrozumieć historię spółki – nie przewiduje następnego ruchu.</Src>
            </Card>
          )}

          <Card title="Dane rynkowe">
            <div className="grid grid-cols-2 gap-3 text-sm tabular-nums sm:grid-cols-4">
              <div><div className="text-xs text-neutral-500">Otwarcie</div>{num(lastBar?.o)}</div>
              <div><div className="text-xs text-neutral-500">Maks. / min. sesji</div>{num(lastBar?.h)} / {num(lastBar?.l)}</div>
              <div><div className="text-xs text-neutral-500">Wolumen</div>{big(lastBar?.v)}</div>
              <div><div className="text-xs text-neutral-500">Od szczytu 12 mies.</div><span className={tone(row?.from_peak)}>{pct(row?.from_peak, 0)}</span></div>
              <div><div className="text-xs text-neutral-500">Kapitalizacja</div>{big(f?.market_cap)}</div>
              <div><div className="text-xs text-neutral-500">Kupno / sprzedaż</div>{num(f?.bid)} / {num(f?.ask)}</div>
              <div><div className="text-xs text-neutral-500">Spread</div>{f?.spread_pct != null ? pct(f.spread_pct, 3).replace("+", "") : "—"}</div>
              <div><div className="text-xs text-neutral-500">Ostatnia sesja</div>{lastBar ? dayOf(lastBar.t) : "—"}</div>
            </div>
            <Src>Otwarcie, skrajne ceny i wolumen pochodzą z ostatniej zakończonej lub trwającej sesji (dane opóźnione). Kapitalizacja i spread są dostępne tylko dla obserwowanych spółek. „—” oznacza brak danych.</Src>
          </Card>
        </>
      )}

      {tab === "Przegląd" && <Overview ticker={t} data={data} />}
      {tab === "Zarząd" && <Management ticker={t} radar={radar} />}
      {tab === "Kalendarz" && <Upcoming ticker={t} data={data} />}
      {tab === "Moja pozycja" && <MyPosition ticker={t} price={price ?? null} cur={cur} />}

      {tab === "Fakty" && (
        <Card title="Historia udokumentowanych wydarzeń">
          {allEvents.length ? <EventList events={allEvents.slice().reverse().map((e, i) => ({ ...e, n: allEvents.length - i, time: "" }))} /> : <NoData what="wydarzenia dla tej spółki (agent zbiera je dla obserwowanych spółek od chwili uruchomienia)" />}
          <Src>Źródła: dokumenty SEC, skaner wiadomości, RADAR wypowiedzi, kalendarz. Każda pozycja ma link do źródła, jeśli jest dostępny.</Src>
        </Card>
      )}

      {tab === "Wartość" && (
        <Card title="Cena a wartość">
          {overlay.values.length === 3 ? (
            <div className="grid grid-cols-3 gap-3 text-sm tabular-nums">
              {["Pesymistyczny", "Bazowy", "Optymistyczny"].map((n, i) => (
                <div key={n}><div className="text-xs text-neutral-500">{n}</div>{num(overlay.values[i])}
                  {price ? <div className={`text-xs ${price > overlay.values[i] ? "text-red-400" : "text-emerald-400"}`}>cena {pct((price / overlay.values[i] - 1) * 100, 0)}</div> : null}</div>
              ))}
            </div>
          ) : <p className="text-sm text-neutral-500">Brak Twojej wyceny tej spółki. Ustaw założenia, a wartości pojawią się jako linie na wykresie.</p>}
          {overlay.avg && <p className="mt-3 text-sm">Twoja średnia cena zakupu: <b>{num(overlay.avg)}</b>{price ? <span className={tone(price / overlay.avg - 1)}> ({pct((price / overlay.avg - 1) * 100, 1)})</span> : null}</p>}
          <p className="mt-3 flex flex-wrap gap-x-4 text-sm">
            <Link className="text-sky-400" href={`/wycena/?t=${encodeURIComponent(t)}`}>Wycena i scenariusze →</Link>
            <Link className="text-sky-400" href="/decyzja/">Karta decyzji →</Link>
            <Link className="text-sky-400" href="/portfel/">Moja pozycja →</Link>
          </p>
          <Src>Linie wyceny pokazują Twoje dzisiejsze założenia – nie są historyczną wartością spółki. Wyceny z przeszłości nie odtwarzamy, bo wymagałoby to wiedzy dostępnej tylko dziś.</Src>
        </Card>
      )}

      {tab === "Charlie" && (
        <Card title="Zapytaj Charliego">
          <textarea rows={3} value={ask.q} onChange={(e) => setAsk({ ...ask, q: e.target.value })} placeholder={`Np. Co musiałoby się wydarzyć, żeby ${t} było warte obecnej ceny?`}
            className="w-full rounded-lg border border-neutral-700 bg-neutral-950 p-2 text-sm text-neutral-100" />
          <div className="mt-2 flex flex-wrap gap-2">
            <button onClick={runAsk} disabled={ask.busy} className="rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold disabled:opacity-50">{ask.busy ? "Myślę…" : "Zapytaj"}</button>
            {ask.text && speech.supported && <button onClick={() => (speech.playing ? speech.stop() : speech.play("a", ask.text))} className="rounded-lg border border-neutral-700 px-3 py-2 text-sm">{speech.playing ? "⏹ zatrzymaj" : "🎧 przeczytaj na głos"}</button>}
          </div>
          {ask.text && <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed">{ask.text}</p>}
          <Src>Charlie odpowiada na podstawie danych zebranych przez agenta, nie przegląda internetu na żywo i nie wydaje poleceń kupna ani sprzedaży. Screenshoty wysyłaj botowi w Telegramie.</Src>
        </Card>
      )}
    </Page>
  );
}

function Overview({ ticker, data }: { ticker: string; data: Data | null }) {
  const b = data?.briefings?.find((x) => x.content?.obserwowane_spolki?.some((s) => s.ticker === ticker));
  const s = b?.content?.obserwowane_spolki.find((x) => x.ticker === ticker);
  if (!b || !s) return <Card title="Przegląd"><NoData what="odprawy opisują tylko obserwowane spółki; dodaj tę spółkę do listy w pliku watchlist.json albo napisz do bota /decyzja TICKER" /></Card>;
  return (
    <Card title="Przegląd" right={<Src>{b.title}, {plTime(b.time)}</Src>}>
      <div className="space-y-3 text-sm">
        {s.co_sie_zmienilo && <div><div className="text-xs text-neutral-500">Co się zmieniło</div>{s.co_sie_zmienilo}</div>}
        <div><div className="text-xs text-neutral-500">Fakty</div>{s.fakty}</div>
        <div><div className="text-xs text-neutral-500">Wartość czy nastroje</div>{s.cena_czy_wartosc}</div>
        {s.argumenty_za && <div><div className="font-semibold text-emerald-300">Argumenty za</div><ul className="list-disc pl-5">{s.argumenty_za.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
        {s.argumenty_przeciw && <div><div className="font-semibold text-red-300">Argumenty przeciw</div><ul className="list-disc pl-5">{s.argumenty_przeciw.map((x, i) => <li key={i}>{x}</li>)}</ul></div>}
        {s.brakujace_dane && <div className="text-amber-300">Brakuje: {s.brakujace_dane}</div>}
      </div>
    </Card>
  );
}

function Management({ ticker, radar }: { ticker: string; radar: Radar | null }) {
  const people = (radar?.people || []).filter((p) => p.companies?.includes(ticker));
  const claims = (radar?.claims || []).filter((c) => c.ticker === ticker).slice(-12).reverse();
  if (!people.length && !claims.length) return <Card title="Zarząd"><NoData what="wypowiedzi i deklaracje zarządu tej spółki (RADAR śledzi osoby związane z obserwowanymi spółkami)" /></Card>;
  return (
    <Card title="Zarząd: obietnice i rezultaty">
      {people.length > 0 && <ul className="mb-3 space-y-1 text-sm">{people.map((p) => <li key={p.name}><b>{p.name}</b> <span className="text-neutral-400">– {p.role}, wypowiedzi: {p.wypowiedzi}, deklaracje: {p.deklaracje}</span></li>)}</ul>}
      <ul className="divide-y divide-neutral-800 text-sm">
        {claims.map((c) => (
          <li key={c.id} className="py-2">
            <div className="text-xs text-neutral-500">{c.data?.slice(0, 10)} · {c.osoba}{c.termin ? ` · termin: ${c.termin}` : ""}</div>
            {c.tresc} <Badge kind={c.status === "spełniona" ? "ok" : c.status === "niespełniona" ? "bad" : "neutral"}>{c.status}</Badge>
          </li>
        ))}
      </ul>
      <Src>Deklaracja zarządu to nie fakt. Status zmienia się dopiero po potwierdzeniu w raporcie spółki. <Link className="text-sky-400" href="/radar/">Pełny RADAR →</Link></Src>
    </Card>
  );
}

function Upcoming({ ticker, data }: { ticker: string; data: Data | null }) {
  const now = new Date().toISOString();
  const ev = (data?.calendar || []).filter((e) => e.date >= now && (e.ticker === ticker || e.title.includes(ticker) || ["fomc", "cpi", "jobs", "ipo"].includes(e.type))).slice(0, 15);
  return (
    <Card title="Kalendarz: spółka, makro, IPO">
      {ev.length ? (
        <ul className="divide-y divide-neutral-800 text-sm">
          {ev.map((e, i) => <li key={i} className="py-2"><span className="text-neutral-500">{plTime(e.date)}</span> – {e.title} <Badge kind={e.confirmed ? "ok" : "warn"}>{e.confirmed ? "potwierdzone" : "niepotwierdzone"}</Badge></li>)}
        </ul>
      ) : <NoData what="nadchodzące wydarzenia" />}
      <Src>Godziny w czasie polskim. <Link className="text-sky-400" href="/kalendarz/">Pełny kalendarz →</Link></Src>
    </Card>
  );
}

function MyPosition({ ticker, price, cur }: { ticker: string; price: number | null; cur: string }) {
  const [pos, setPos] = useState<Portfolio["positions"][number] | null>(null);
  useEffect(() => {
    try { const p = JSON.parse(localStorage.getItem("portfel") || "null") as Portfolio | null; setPos(p?.positions?.find((x) => x.ticker === ticker && x.qty > 0) || null); } catch { setPos(null); }
  }, [ticker]);
  if (!pos) return <Card title="Moja pozycja"><p className="text-sm text-neutral-400">Nie masz zapisanej pozycji w {ticker}. <Link className="text-sky-400" href="/portfel/">Dodaj w Portfelu →</Link></p></Card>;
  const result = price != null ? (price - pos.avg) * pos.qty : null;
  return (
    <Card title="Moja pozycja">
      <div className="grid grid-cols-2 gap-3 text-sm tabular-nums sm:grid-cols-4">
        <div><div className="text-xs text-neutral-500">Liczba akcji</div>{num(pos.qty, 4)}</div>
        <div><div className="text-xs text-neutral-500">Średnia cena zakupu</div>{num(pos.avg)} {pos.currency}</div>
        <div><div className="text-xs text-neutral-500">Wartość teraz</div>{price != null ? `${num(price * pos.qty)} ${cur}` : "—"}</div>
        <div><div className="text-xs text-neutral-500">Wynik przed kosztami</div><span className={tone(result)}>{result != null ? `${num(result)} (${pct((price! / pos.avg - 1) * 100, 1)})` : "—"}</span></div>
      </div>
      <Src>Wynik bez prowizji, kosztu wymiany walut i podatku – dokładny próg rentowności policzysz w <Link className="text-sky-400" href="/kalkulator/">Kalkulatorze</Link>. Dane pozycji są zapisane tylko w tej przeglądarce.</Src>
    </Card>
  );
}

function EventList({ events }: { events: Marked[] }) {
  return (
    <ul className="mt-1 space-y-2 text-sm">
      {events.map((e, i) => (
        <li key={i} className="flex gap-2">
          <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-amber-400 text-[11px] font-bold text-black">{e.n}</span>
          <span><span className="text-neutral-500">{e.date.slice(0, 10)} · {e.kind}</span><br />{e.title}
            {e.detail && <span className="text-neutral-400"> ({e.detail})</span>}{" "}
            {e.url ? <a className="text-sky-400 underline" href={e.url} target="_blank" rel="noreferrer">{e.source}</a> : <span className="text-neutral-500">{e.source}</span>}</span>
        </li>
      ))}
    </ul>
  );
}

export default function ChartPage() {
  return <Suspense><Inner /></Suspense>;
}
