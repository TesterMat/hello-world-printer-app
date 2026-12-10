// Dane i obliczenia dla panelu spółki: agregacja interwałów, statystyki zakresu, wydarzenia na wykresie.
import type { Data } from "./data";
import type { Radar } from "./radar";

export type Bar = { t: string | number; o: number; h: number; l: number; c: number; v: number };
export type RawCandle = [string | number, number, number, number, number, number];
export const toBars = (c: RawCandle[]): Bar[] => c.map(([t, o, h, l, cl, v]) => ({ t, o, h, l, c: cl, v }));

export const INTRADAY = ["1m", "5m", "15m", "30m", "1h"] as const;
export const DAILY = ["1D", "1W", "1M"] as const;
export type Interval = (typeof INTRADAY)[number] | (typeof DAILY)[number];
export const isIntraday = (i: Interval) => (INTRADAY as readonly string[]).includes(i);

/** Dzień w formacie RRRR-MM-DD dla słupka dziennego lub śróddziennego (epoka w sekundach). */
export const dayOf = (t: string | number) => (typeof t === "string" ? t.slice(0, 10) : new Date(t * 1000).toISOString().slice(0, 10));

/** Łączy słupki dzienne w tygodniowe (od poniedziałku) lub miesięczne. Niczego nie dopisuje – braki zostają brakami. */
export function aggregate(daily: Bar[], to: "1W" | "1M"): Bar[] {
  const key = (d: string) => {
    if (to === "1M") return d.slice(0, 7) + "-01";
    const dt = new Date(d + "T00:00:00Z");
    dt.setUTCDate(dt.getUTCDate() - ((dt.getUTCDay() + 6) % 7));
    return dt.toISOString().slice(0, 10);
  };
  const out: Bar[] = [];
  for (const b of daily) {
    const k = key(String(b.t));
    const last = out[out.length - 1];
    if (last && last.t === k) { last.h = Math.max(last.h, b.h); last.l = Math.min(last.l, b.l); last.c = b.c; last.v += b.v; }
    else out.push({ ...b, t: k });
  }
  return out;
}

export type RangeStats = {
  from: string; to: string; first: number; last: number; change: number; pct: number;
  max: number; min: number; volume: number; maxDrawdown: number; bars: number;
};

/** Statystyki fragmentu wykresu: zmiana, skrajne ceny, wolumen i największe obsunięcie od szczytu. */
export function rangeStats(bars: Bar[]): RangeStats | null {
  if (bars.length < 2) return null;
  const first = bars[0].c, last = bars[bars.length - 1].c;
  let peak = bars[0].c, dd = 0;
  for (const b of bars) { peak = Math.max(peak, b.c); dd = Math.min(dd, b.c / peak - 1); }
  return {
    from: dayOf(bars[0].t), to: dayOf(bars[bars.length - 1].t), first, last, change: last - first, pct: (last / first - 1) * 100,
    max: Math.max(...bars.map((b) => b.h)), min: Math.min(...bars.map((b) => b.l)),
    volume: bars.reduce((a, b) => a + b.v, 0), maxDrawdown: dd * 100, bars: bars.length,
  };
}

export type ChartEvent = { date: string; kind: string; title: string; detail?: string; url?: string; source: string };

/** Udokumentowane wydarzenia dotyczące spółki z bazy agenta (dokumenty SEC, alerty, wypowiedzi, kalendarz). */
export function companyEvents(ticker: string, data: Data | null, radar: Radar | null): ChartEvent[] {
  const out: ChartEvent[] = [];
  const c = data?.companies?.find((x) => x.ticker === ticker);
  for (const f of c?.identity?.filings || []) out.push({ date: f.date, kind: "Dokument", title: `${f.form} – ${f.opis}`, url: f.url, source: "SEC EDGAR" });
  for (const a of data?.alerts || []) {
    const s = a.signal;
    if (s?.spolki?.some((x) => x.ticker === ticker)) out.push({ date: a.time, kind: s.wartosc_czy_nastroje === "wartość" ? "Fakt (wartość)" : "Alert", title: s.co_sie_wydarzylo, detail: s.dlaczego_wazne, url: s.zrodla?.[0], source: "skaner wiadomości" });
  }
  for (const s of radar?.statements || []) {
    if (s.analiza?.spolki?.includes(ticker)) out.push({ date: s.published, kind: "Wypowiedź", title: `${s.analiza.kto}: ${s.analiza.nowa_informacja}`, detail: s.analiza.wartosc_czy_nastroje, url: s.url, source: s.source });
  }
  const today = new Date().toISOString();
  for (const e of data?.calendar || []) {
    if (e.date <= today && (e.ticker === ticker || e.type === "fomc")) out.push({ date: e.date, kind: e.type === "fomc" ? "Stopy procentowe" : "Kalendarz", title: e.title, url: e.url, source: e.source });
  }
  return out.sort((a, b) => a.date.localeCompare(b.date));
}

/** Status sesji w USA na podstawie godzin z kalendarza giełdowego agenta. */
export function usSession(session: Data["session"], now = Date.now()): { label: string; cls: string } {
  if (!session?.date) return { label: "status sesji nieznany", cls: "text-neutral-500" };
  if (!session.is_session || !session.open || !session.close) return { label: "rynek w USA zamknięty (weekend lub święto)", cls: "text-neutral-400" };
  const open = Date.parse(session.open), close = Date.parse(session.close);
  if (now >= open && now < close) return { label: "sesja regularna w USA", cls: "text-emerald-400" };
  if (now >= open - 5.5 * 3600e3 && now < open) return { label: "handel przed sesją (premarket)", cls: "text-amber-400" };
  if (now >= close && now < close + 4 * 3600e3) return { label: "handel po sesji (after-hours)", cls: "text-amber-400" };
  return { label: "rynek w USA zamknięty", cls: "text-neutral-400" };
}
