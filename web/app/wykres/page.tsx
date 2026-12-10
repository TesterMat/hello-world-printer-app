"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { CandlestickSeries, ColorType, HistogramSeries, LineSeries, createChart, type IPriceLine, type ISeriesApi } from "lightweight-charts";
import { Card, NoData, Page, Src } from "@/components/ui";
import { Pills } from "@/components/fields";
import { useLive } from "@/components/live";
import { BASE, num, pct, plTime, tone, useData } from "@/lib/data";

type Candle = [string, number, number, number, number, number];
type ChartDoc = { ticker: string; name: string; currency: string; source: string; updated: string; candles: Candle[] };
const RANGES = { "1M": 22, "3M": 66, "6M": 130, "1R": 252, "2L": 9999 } as const;
type Range = keyof typeof RANGES;

const sma = (c: Candle[], n: number) =>
  c.map((_, i) => (i + 1 < n ? null : { time: c[i][0], value: c.slice(i + 1 - n, i + 1).reduce((a, x) => a + x[4], 0) / n }))
    .filter((x): x is { time: string; value: number } => x !== null);

function Chart({ doc, range, levels, livePrice }: { doc: ChartDoc; range: Range; levels: number[]; livePrice: number | null }) {
  const box = useRef<HTMLDivElement>(null);
  const series = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const liveLine = useRef<IPriceLine | null>(null);
  const lv = levels.join(",");

  useEffect(() => {
    if (!box.current) return;
    const chart = createChart(box.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#a3a3a3", attributionLogo: true },
      grid: { vertLines: { color: "#1f1f1f" }, horzLines: { color: "#1f1f1f" } },
      rightPriceScale: { borderColor: "#333" }, timeScale: { borderColor: "#333" },
    });
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: "#34d399", downColor: "#f87171", borderVisible: false, wickUpColor: "#34d399", wickDownColor: "#f87171",
    });
    candles.setData(doc.candles.map(([time, open, high, low, close]) => ({ time, open, high, low, close })));
    const vol = chart.addSeries(HistogramSeries, { priceFormat: { type: "volume" }, priceScaleId: "vol", lastValueVisible: false, priceLineVisible: false });
    chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } });
    candles.priceScale().applyOptions({ scaleMargins: { top: 0.06, bottom: 0.2 } });
    // skala wolumenu powstaje dopiero z serią, dlatego marginesy ustawiamy po jej dodaniu
    vol.setData(doc.candles.map((c) => ({ time: c[0], value: c[5], color: c[4] >= c[1] ? "#34d39955" : "#f8717155" })));
    for (const [n, color] of [[20, "#38bdf8"], [50, "#fbbf24"], [200, "#c084fc"]] as const) {
      const line = chart.addSeries(LineSeries, { color, lineWidth: 1, lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false });
      line.setData(sma(doc.candles, n));
    }
    lv.split(",").filter(Boolean).forEach((p) =>
      candles.createPriceLine({ price: Number(p), color: "#22d3ee", lineStyle: 2, lineWidth: 1, axisLabelVisible: true, title: "Twój poziom kupna" }));
    const year = doc.candles.slice(-252);
    if (year.length) candles.createPriceLine({ price: Math.max(...year.map((c) => c[4])), color: "#737373", lineStyle: 1, lineWidth: 1, axisLabelVisible: false, title: "szczyt 12 mies." });
    const n = doc.candles.length, show = Math.min(RANGES[range], n);
    if (show >= n) chart.timeScale().fitContent();
    else chart.timeScale().setVisibleLogicalRange({ from: n - show, to: n + 2 });
    series.current = candles;
    liveLine.current = null;
    return () => { series.current = null; chart.remove(); };
  }, [doc, range, lv]);

  useEffect(() => {
    const s = series.current;
    if (!s || livePrice == null) return;
    if (liveLine.current) liveLine.current.applyOptions({ price: livePrice });
    else liveLine.current = s.createPriceLine({ price: livePrice, color: "#f5f5f5", lineStyle: 0, lineWidth: 1, axisLabelVisible: true, title: "na żywo" });
  }, [livePrice, doc, range, lv]);

  return <div ref={box} className="h-[420px] w-full" />;
}

function Inner() {
  const params = useSearchParams();
  const { data } = useData();
  const { live } = useLive();
  const rows = useMemo(() => data?.world?.rows || [], [data]);
  const [ticker, setTicker] = useState("");
  const [range, setRange] = useState<Range>("6M");
  const [doc, setDoc] = useState<ChartDoc | null>(null);
  const [err, setErr] = useState(false);
  const t = ticker || params.get("t") || rows[0]?.ticker || "";

  useEffect(() => {
    if (!t) return;
    let alive = true;
    const load = () => fetch(`${BASE}/data/charts/${encodeURIComponent(t)}.json`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d) => { if (alive) { setDoc(d); setErr(false); } })
      .catch(() => { if (alive) { setDoc(null); setErr(true); } });
    load();
    const id = setInterval(load, 5 * 60 * 1000);
    return () => { alive = false; clearInterval(id); };
  }, [t]);

  const row = rows.find((r) => r.ticker === t);
  const levels = (data?.plan || []).filter((l) => l.ticker === t).map((l) => l.cena);
  const livePrice = live?.tickers?.[t]?.price ?? null;
  const price = livePrice ?? row?.price;
  return (
    <Page title="Wykres">
      <Card>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <select value={t} onChange={(e) => setTicker(e.target.value)} className="max-w-[60%]">
            {!row && t && <option value={t}>{t}</option>}
            {rows.map((r) => <option key={r.ticker} value={r.ticker}>{r.name} ({r.ticker})</option>)}
          </select>
          <span className="text-xl tabular-nums">{num(price)} <span className="text-xs text-neutral-500">{doc?.currency || row?.currency}</span></span>
          {row && <span className={`tabular-nums ${tone(row.change_pct)}`}>{pct(row.change_pct, 2)}</span>}
          {livePrice != null && <span className="text-xs text-emerald-400">● na żywo</span>}
        </div>
        <div className="mb-2"><Pills items={Object.keys(RANGES) as Range[]} value={range} on={setRange} /></div>
        {doc?.candles?.length ? <Chart doc={doc} range={range} levels={levels} livePrice={livePrice} />
          : <NoData what={err ? `wykres ${t} – pojawi się po najbliższym odświeżeniu przez agenta` : "ładuję wykres"} />}
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-neutral-400">
          <span><span className="text-sky-400">━</span> średnia z 20 sesji</span>
          <span><span className="text-amber-400">━</span> średnia z 50 sesji</span>
          <span><span className="text-purple-400">━</span> średnia z 200 sesji</span>
          <span><span className="text-cyan-400">┅</span> Twój poziom kupna</span>
        </div>
        {row && (
          <div className="mt-3 grid grid-cols-2 gap-2 text-sm tabular-nums sm:grid-cols-4">
            <div><div className="text-xs text-neutral-500">Miesiąc</div><span className={tone(row.change_1m)}>{pct(row.change_1m, 1)}</span></div>
            <div><div className="text-xs text-neutral-500">3 miesiące</div><span className={tone(row.change_3m)}>{pct(row.change_3m, 1)}</span></div>
            <div><div className="text-xs text-neutral-500">Rok</div><span className={tone(row.change_1y)}>{pct(row.change_1y, 1)}</span></div>
            <div><div className="text-xs text-neutral-500">Od szczytu 12 mies.</div><span className={tone(row.from_peak)}>{pct(row.from_peak, 0)}</span></div>
          </div>
        )}
        <p className="mt-3 text-sm">
          {levels.length ? `Twoje poziomy kupna: ${levels.map((l) => num(l)).join(", ")}.` : `Chcesz sygnał przy konkretnej cenie? Napisz do bota: /kup ${t} CENA`}
          {" "}<Link className="text-sky-400" href={`/decyzja/`}>Lista kontrolna przed decyzją →</Link>
        </p>
        <Src>{doc ? `${doc.source}. Świece dzienne, stan na ${plTime(doc.updated)}.` : ""} Przesuwaj i powiększaj wykres palcem lub myszką. Średnie kroczące opisują przeszłość – nie przewidują kursu. Wykres: TradingView Lightweight Charts.</Src>
      </Card>
    </Page>
  );
}

export default function ChartPage() {
  return <Suspense><Inner /></Suspense>;
}
