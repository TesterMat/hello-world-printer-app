"use client";
import { useJson } from "@/lib/data";

export type Window = { zmiana_proc: number; wolumen?: number };
export type ReactionSide = { ticker: string; przed?: number; blad?: string } & Record<string, Window | number | string | undefined>;
export type Analysis = {
  istotna: boolean; pewnosc: number; kto: string; stanowisko: string; kiedy_i_gdzie: string; co_powiedzial: string;
  cytaty: { oryginal: string; tlumaczenie: string }[]; cytaty_odrzucone?: number; pelna_tresc?: boolean;
  kontekst: string; nowa_informacja: string; zmiana_deklaracji: { czy: string; wyjasnienie: string };
  dane_czy_obietnice: string;
  warstwy: { fakty: string[]; deklaracje_zarzadu: string[]; opinie: string[]; interpretacja_ai: string[] };
  wplyw_cena_krotko: { kierunek: string; uzasadnienie: string };
  wplyw_wartosc_dlugo: { kierunek: string; uzasadnienie: string };
  wartosc_czy_nastroje: string; argumenty_przeciwne: string; do_potwierdzenia: string[]; spolki: string[];
  propozycja_wyceny: { czy: boolean; ticker: string; niepewnosc: string; odrzucono?: string };
};
export type Proposal = {
  ticker: string; poprzednia_wycena: number | null; nowa_wycena: number | null; przyczyna: string; niepewnosc: string;
  cena_rynkowa: number | null; margines_bezpieczenstwa: number | null; status: string;
  zmiany: { parametr: string; opis: string; bylo: number; jest: number; uzasadnienie: string }[];
};
export type Statement = {
  id: string; published: string; detected: string; title: string; url: string; source: string; source_type: string;
  official: boolean; people: string[]; analiza: Analysis; alert_sent?: boolean; wycena?: Proposal | null;
  inne_zrodla?: { zrodlo: string; url: string; tytul: string }[];
  reakcja?: { ticker: string; sector: string; spread_w_chwili_wykrycia?: { spread_proc?: number | null };
    pomiar?: { spolka?: ReactionSide; sektor?: ReactionSide; rynek?: ReactionSide; nadwyzka_vs_rynek?: Record<string, number>;
      kompletne?: boolean; uwaga?: string } };
};
export type Person = {
  name: string; role: string; org: string; type: string; companies: string[]; zweryfikowano: string | null; zrodlo?: string;
  wypowiedzi: number; deklaracje: number; statusy: Record<string, number>; sygnaly: string[];
  transakcje: { data: string; opis: string; akcje: number | null; cena: number | null; plan_10b5_1: boolean; url: string }[];
};
export type Claim = {
  id: string; osoba: string; stanowisko: string; ticker: string; typ: string; tresc: string; cytat: string; wartosc: string;
  termin: string | null; data: string; zrodlo: string; status: string; ocena: string | null;
};
export type Relation = { podmiot: string; typ: string; opis: string; dowod: string; zrodlo: string; url?: string };
export type RadarEvent = {
  id: string; title: string; date: string; type: string; source: string; url: string; confirmed: boolean; note?: string;
  companies: string[]; remind_minutes: number; origin: string;
};
export type Radar = {
  generated_at: string; sources: Record<string, string>; statements: Statement[]; people: Person[];
  roles: { role: string; type: string }[]; claims: Claim[];
  facts: Record<string, Record<string, { start: string | null; end: string; val: number; form: string }[]>>;
  relations: Record<string, { ticker: string; relacje: Relation[]; status: string; zrodlo_dokumentu: string | null }>;
  models: Record<string, { wycena_na_akcje: number | null; model: Record<string, number> }>;
  events: RadarEvent[];
  post_analyses: Record<string, { time: string; event: string; co_sie_wydarzylo: string; kluczowe_liczby: string[];
    zgodnosc_z_wczesniejszymi_deklaracjami: string; dlaczego_wazne: string; wartosc_czy_nastroje: string; do_potwierdzenia: string[] }>;
  pending_titles: string[];
};

export const useRadar = () => useJson<Radar>("radar.json");

export function downloadIcs(e: { title: string; date: string; note?: string; url?: string }, minutesBefore = 60) {
  const d = new Date(e.date);
  const fmt = (x: Date) => x.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
  const end = new Date(d.getTime() + 60 * 60000);
  const esc = (s: string) => (s || "").replace(/[,;\\]/g, (m) => "\\" + m).replace(/\n/g, "\\n");
  const ics = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//RationalInvestor//PL", "BEGIN:VEVENT",
    `UID:${fmt(d)}-${Math.abs([...e.title].reduce((a, c) => a * 31 + c.charCodeAt(0), 7))}@rational-investor`,
    `DTSTAMP:${fmt(new Date())}`, `DTSTART:${fmt(d)}`, `DTEND:${fmt(end)}`, `SUMMARY:${esc(e.title)}`,
    `DESCRIPTION:${esc((e.note || "") + (e.url ? "\n" + e.url : ""))}`,
    "BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${esc(e.title)}`, `TRIGGER:-PT${minutesBefore}M`, "END:VALARM",
    "END:VEVENT", "END:VCALENDAR"].join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([ics], { type: "text/calendar" }));
  a.download = "przypomnienie.ics";
  a.click();
}

/** Margines bezpieczeństwa = (wartość − cena) / wartość; ujemny oznacza cenę powyżej wyceny. */
export const mos = (m: number | null | undefined) =>
  m == null ? "—" : m >= 0 ? `${(m * 100).toFixed(0)}%` : `brak – cena ${((1 / (1 - m) - 1) * 100).toFixed(0)}% powyżej wyceny`;
