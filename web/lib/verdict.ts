// Główne pytanie aplikacji: czy zmieniła się wartość przedsiębiorstwa, czy tylko emocje ludzi handlujących jego akcjami?
import type { Data } from "./data";
import type { Radar } from "./radar";
import { perShare, type Inputs, type Scenario } from "./valuation";

export type Evidence = { time: string; text: string; kind: string; url?: string; source: string };
export type Verdict = {
  ticker: string; price: number | null; change: number | null;
  value: number | null; valueSource: string; deviation: number | null;
  verdict: "wartosc" | "emocje" | "oba" | "spokoj" | "brak";
  headline: string; explanation: string; value_evidence: Evidence[]; mood_evidence: Evidence[];
};

const MOVE = 2; // % dziennie, od którego ruch uznajemy za istotny
const HOURS = 48;

/** Wartość z Twojego modelu (Wycena, zapis lokalny) albo – zastępczo – z modelu agenta. */
export function userValue(ticker: string): number | null {
  try {
    const i = JSON.parse(localStorage.getItem(`wycena-in-${ticker}`) || "null") as Inputs | null;
    const s = JSON.parse(localStorage.getItem(`wycena-sc-${ticker}`) || "null") as Scenario[] | null;
    if (i && s?.[1]) { const v = perShare(i, s[1]); return Number.isFinite(v) && v > 0 ? v : null; }
  } catch {}
  return null;
}

export function verdictFor(ticker: string, data: Data | null, radar: Radar | null, mine: number | null, now = Date.now()): Verdict {
  const q = data?.quotes?.[ticker];
  const f = data?.companies?.find((c) => c.ticker === ticker)?.fundamentals;
  const price = q?.price ?? f?.price ?? null;
  const change = q?.change_pct ?? null;
  const agent = radar?.models?.[ticker]?.wycena_na_akcje ?? null;
  const value = mine ?? (agent && agent > 0 ? agent : null);
  const valueSource = mine ? "Twój model (Wycena, scenariusz bazowy)" : value ? "model agenta – założenia przykładowe, ustaw własne w Wycenie" : "brak wyceny";
  const deviation = value && price ? (price / value - 1) * 100 : null;

  const since = now - HOURS * 3600e3;
  const ev: { e: Evidence; v: string }[] = [];
  for (const s of radar?.statements || []) {
    if (!s.analiza.istotna || !s.analiza.spolki.includes(ticker) || Date.parse(s.published) < since) continue;
    ev.push({ v: s.analiza.wartosc_czy_nastroje, e: { time: s.published, text: `${s.analiza.kto}: ${s.analiza.nowa_informacja}`, kind: s.analiza.dane_czy_obietnice, url: s.url, source: s.source } });
  }
  for (const a of data?.alerts || []) {
    const sg = a.signal;
    if (!sg?.istotny || Date.parse(a.time) < since || !sg.spolki.some((x) => x.ticker === ticker)) continue;
    ev.push({ v: sg.wartosc_czy_nastroje, e: { time: a.time, text: sg.co_sie_wydarzylo, kind: "wiadomość", source: sg.zrodla?.[0] || "skaner" } });
  }
  const value_evidence = ev.filter((x) => x.v === "wartość firmy" || x.v === "oba").map((x) => x.e);
  const mood_evidence = ev.filter((x) => x.v === "nastroje rynku" || x.v === "niejasne").map((x) => x.e);
  const moved = change != null && Math.abs(change) >= MOVE;
  const dir = change != null && change > 0 ? "wzrósł" : "spadł";

  let verdict: Verdict["verdict"], headline: string, explanation: string;
  if (price == null) {
    verdict = "brak"; headline = "Brak zweryfikowanych danych";
    explanation = "Nie ma aktualnej ceny – nie da się ocenić.";
  } else if (value_evidence.length && moved) {
    verdict = mood_evidence.length ? "oba" : "wartosc";
    headline = `Kurs ${dir} o ${Math.abs(change!).toFixed(1)}% – są nowe informacje o fundamentach`;
    explanation = "Pojawiły się dane, które mogą zmienić wartość firmy (przychody, marże, klienci, kontrakty). Sprawdź je i zaktualizuj model, zanim uznasz ruch za okazję lub przesadę.";
  } else if (value_evidence.length) {
    verdict = "wartosc"; headline = "Nowe informacje o fundamentach, kurs jeszcze bez dużej reakcji";
    explanation = "Sprawdź, czy informacja zmienia Twoje założenia. Rynek mógł jej jeszcze nie wycenić albo uznać za mało ważną.";
  } else if (moved) {
    verdict = "emocje";
    headline = `Kurs ${dir} o ${Math.abs(change!).toFixed(1)}% – nie znaleziono nowych danych o fundamentach`;
    explanation = "W ostatnich 48 h nie wykryliśmy informacji zmieniających przychody, marże ani pozycję firmy. Ruch wygląda na nastroje, przepływy kapitału lub podaż/popyt akcji – ale mogliśmy czegoś nie zauważyć (np. komentarza analityka spoza źródeł).";
  } else {
    verdict = "spokoj"; headline = "Bez istotnej zmiany";
    explanation = "Ani kurs, ani informacje o fundamentach nie zmieniły się istotnie.";
  }
  return { ticker, price, change, value, valueSource, deviation, verdict, headline, explanation, value_evidence, mood_evidence };
}

export const VERDICT_STYLE: Record<Verdict["verdict"], { label: string; cls: string }> = {
  wartosc: { label: "ZMIANA WARTOŚCI?", cls: "bg-sky-900 text-sky-200" },
  oba: { label: "WARTOŚĆ + EMOCJE", cls: "bg-violet-900 text-violet-200" },
  emocje: { label: "EMOCJE RYNKU", cls: "bg-amber-900 text-amber-200" },
  spokoj: { label: "SPOKÓJ", cls: "bg-neutral-800 text-neutral-300" },
  brak: { label: "BRAK DANYCH", cls: "bg-neutral-800 text-neutral-400" },
};

/** Odchylenie ceny od wartości w słowach. */
export function deviationText(d: number | null): string {
  if (d == null) return "—";
  const a = Math.abs(d).toFixed(0);
  if (Math.abs(d) < 5) return `cena blisko wartości (${d > 0 ? "+" : ""}${d.toFixed(0)}%)`;
  return d > 0 ? `cena ${a}% powyżej wartości` : `cena ${a}% poniżej wartości`;
}
