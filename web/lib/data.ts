"use client";
import { useEffect, useState } from "react";

export const BASE = process.env.NEXT_PUBLIC_BASE_PATH || "";

export type Quote = {
  name: string; group: string; price: number; prev_close: number | null;
  change_pct: number | null; as_of?: string; source?: string;
};
export type Rate = { name: string; value: number; prev: number | null; date: string; source: string; url: string };
export type News = {
  section: string; title: string; link: string; source: string; published: string; key: string; verification: string;
};
export type CalEvent = {
  date: string; title: string; type: string; source: string; url: string; confirmed: boolean; note?: string; ticker?: string;
};
export type Explainer = { co: string; dlaczego: string; mechanizm: string; wzrost: string; spadek: string; w_cenie: string; obserwuj: string };
export type Filing = { form: string; opis: string; date: string; url: string };
export type Fundamentals = {
  available: boolean; status?: string; source?: string;
  price?: number; pre_market?: number; post_market?: number; bid?: number; ask?: number; spread_pct?: number;
  volume?: number; avg_volume?: number; market_cap?: number; enterprise_value?: number; shares?: number;
  float_shares?: number; revenue?: number; revenue_growth?: number; gross_margin?: number; operating_margin?: number;
  net_margin?: number; net_income?: number; fcf?: number; ocf?: number; cash?: number; debt?: number; roe?: number;
  pe?: number; forward_pe?: number; ev_revenue?: number; ev_ebitda?: number; analyst_rating?: string;
  analysts?: number; target_mean?: number; inst_pct?: number; insider_pct?: number; long_name?: string;
  reverse_dcf?: { zalozenia: { stopa_dyskontowa: number; wzrost_terminalny: number; lata: number };
    wzrost_fcf_w_cenie: number | null; wzrost_przychodow_przy_marzy_fcf_25proc: number | null };
};
export type Company = {
  ticker: string; name: string; alerts: { above: number | null; below: number | null };
  identity: { verified: boolean; status: string; cik?: string; legal_name?: string; exchange?: string; url?: string; filings: Filing[] };
  fundamentals: Fundamentals; history?: { d: string; c: number }[];
};
export type Briefing = {
  id: string; slot: string; title: string; time: string; text: string;
  content: null | {
    co_musze_wiedziec: string[]; zmiany_od_poprzedniego: string; wydarzenia_gospodarcze: string;
    obserwowane_spolki: { ticker: string; fakty: string; cena_czy_wartosc: string; co_sie_zmienilo?: string; argumenty_za?: string[];
      argumenty_przeciw?: string[]; czy_dane_wystarczaja?: string; brakujace_dane?: string }[];
    dziewiec_pytan?: Record<string, string>; jutro?: string; glos?: { s15: string; s60: string; s180: string };
    sektor_i_dolar: string; czynniki_wzrostowe: string[]; czynniki_spadkowe: string[]; najwieksze_ryzyka: string[];
    scenariusze: { nazwa: string; opis: string; co_by_go_potwierdzilo: string }[]; brakujace_informacje: string[];
  };
};
export type Signal = {
  istotny: boolean; pewnosc: number; co_sie_wydarzylo: string; dlaczego_wazne: string; wartosc_czy_nastroje: string;
  kierunek_ceny: string; spolki: { ticker: string; kierunek: string; dlaczego: string }[];
  argumenty_przeciwne: string; do_potwierdzenia: string; zrodla: string[]; kategoria?: string; niepewnosc?: string;
};
export type Alert = { time: string; text: string; signal: Signal | null; priority?: string };
export type Notification = {
  time: string; subject: string; priority: string; link?: string | null; skipped?: string | null;
  channels: Record<string, { status: string; attempts: number; error?: string | null }>;
};
export type Notifications = { items: Notification[]; health: Record<string, { ok?: string; error?: string; error_time?: string; fails?: number }> };
export type WorldRow = {
  ticker: string; name: string; country: string; region: string; sector: string; type?: string; theme?: string;
  currency: string; price: number; as_of: string;
  change_pct: number | null; change_1m: number | null; change_3m?: number | null; change_1y?: number | null; peak: number; from_peak: number | null;
};
export type PlanLevel = { ticker: string; cena: number; kwota_pln?: number | null; armed?: boolean };
export type World = { updated: string; rows: WorldRow[]; missing: string[]; source: string };
export type Data = {
  meta: { generated_at: string; sources: Record<string, string>; zasada: string };
  quotes: Record<string, Quote>; rates: Record<string, Rate>; news: News[]; calendar: CalEvent[];
  explainers: Record<string, Explainer>; companies: Company[]; briefings: Briefing[]; alerts: Alert[];
  last_signal: Signal | null; world?: World | null; plan?: PlanLevel[];
  notifications?: Notifications | null; price_rules?: { steps: number[]; rules: string[] };
  session?: { date?: string; is_session?: boolean; open?: string; close?: string };
};

export function useData() {
  return useJson<Data>("latest.json");
}

export function useJson<T>(file: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      fetch(`${BASE}/data/${file}`, { cache: "no-store" })
        .then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
        .then((d) => { if (alive) { setData(d); setError(null); } })
        .catch((e) => alive && setError(String(e)));
    load();
    const id = setInterval(load, 5 * 60 * 1000);
    return () => { alive = false; clearInterval(id); };
  }, [file]);
  return { data, error };
}

export function useStored<T>(key: string, initial: T) {
  const [v, setV] = useState<T>(initial);
  useEffect(() => {
    try { const s = localStorage.getItem(key); if (s) setV(JSON.parse(s)); } catch {}
  }, [key]);
  const set = (x: T) => { setV(x); try { localStorage.setItem(key, JSON.stringify(x)); } catch {} };
  return [v, set] as const;
}

const PL = "pl-PL";
export const num = (v?: number | null, d = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : v.toLocaleString(PL, { minimumFractionDigits: d, maximumFractionDigits: d });
export const pct = (v?: number | null, d = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : `${v > 0 ? "+" : ""}${v.toLocaleString(PL, { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
export const big = (v?: number | null) => {
  if (v === null || v === undefined) return "—";
  const a = Math.abs(v);
  if (a >= 1e12) return `${num(v / 1e12, 2)} bln`;
  if (a >= 1e9) return `${num(v / 1e9, 1)} mld`;
  if (a >= 1e6) return `${num(v / 1e6, 1)} mln`;
  return num(v, 0);
};
export const plTime = (iso: string, withDate = true) =>
  new Date(iso).toLocaleString(PL, {
    timeZone: "Europe/Warsaw", hour: "2-digit", minute: "2-digit",
    ...(withDate ? { day: "2-digit", month: "2-digit" } : {}),
  });
export const tone = (v?: number | null) =>
  v === null || v === undefined ? "text-neutral-400" : v > 0 ? "text-emerald-400" : v < 0 ? "text-red-400" : "text-neutral-400";
