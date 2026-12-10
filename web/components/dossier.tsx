"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge, Card, NoData, Src } from "@/components/ui";
import { num, pct, plTime, tone, type Data } from "@/lib/data";
import { deviationText, userValue } from "@/lib/verdict";

const ENOUGH: Record<string, string> = { tak: "text-emerald-400", "częściowo": "text-amber-400", nie: "text-red-400" };

/** Karta decyzji: fakty z ostatniej odprawy, cena, wycena użytkownika, wydarzenia i dokumenty. Bez sygnału kup/sprzedaj. */
export function Dossier({ data }: { data: Data | null }) {
  const companies = data?.companies || [];
  const [t, setT] = useState("");
  const ticker = t || companies[0]?.ticker || "";
  const [value, setValue] = useState<number | null>(null);
  useEffect(() => { if (ticker) setValue(userValue(ticker)); }, [ticker]);
  if (!companies.length) return <Card title="Karta decyzji"><NoData what="obserwowane spółki" /></Card>;
  const c = companies.find((x) => x.ticker === ticker)!;
  const q = data?.quotes?.[ticker];
  const b = data?.briefings?.find((x) => x.content?.obserwowane_spolki?.some((s) => s.ticker === ticker && s.argumenty_za));
  const s = b?.content?.obserwowane_spolki.find((x) => x.ticker === ticker);
  const now = new Date().toISOString();
  const events = (data?.calendar || []).filter((e) => e.date >= now && (e.ticker === ticker || e.title.includes(ticker) || ["fomc", "cpi", "jobs"].includes(e.type))).slice(0, 5);
  const dev = value && q?.price ? q.price / value - 1 : null;
  return (
    <Card title="Karta decyzji" right={<select value={ticker} onChange={(e) => setT(e.target.value)} className="!w-auto">{companies.map((x) => <option key={x.ticker}>{x.ticker}</option>)}</select>}>
      <p className="mb-3 text-xs text-neutral-400">Czy obecne fakty uzasadniają rozważenie inwestycji w {c.name}? Karta zbiera dowody – decyzja należy do Ciebie.</p>
      <div className="grid grid-cols-2 gap-3 text-sm tabular-nums">
        <div><div className="text-xs text-neutral-500">Cena</div>{num(q?.price)} <span className={tone(q?.change_pct)}>{pct(q?.change_pct, 1)}</span>
          <div className="text-xs text-neutral-500">{q?.source || "brak notowania"}{q?.as_of ? `, ${q.as_of.slice(0, 16).replace("T", " ")}` : ""}</div></div>
        <div><div className="text-xs text-neutral-500">Status instrumentu</div><Badge kind={c.identity.verified ? "ok" : "warn"}>{c.identity.verified ? "zweryfikowany w SEC" : "niezweryfikowany"}</Badge>
          <div className="text-xs text-neutral-500">{c.identity.exchange || c.identity.status}</div></div>
        <div><div className="text-xs text-neutral-500">Twoja wycena</div>{value ? num(value) : <Link className="text-sky-400" href={`/wycena/?t=${ticker}`}>ustaw →</Link>}</div>
        <div><div className="text-xs text-neutral-500">Cena vs wartość</div><span className={dev == null ? "" : dev > 0 ? "text-red-400" : "text-emerald-400"}>{deviationText(dev)}</span></div>
      </div>
      {s ? (
        <div className="mt-4 space-y-3 text-sm">
          <div><div className="text-xs text-neutral-500">Co się zmieniło ({b!.title}, {plTime(b!.time)})</div>{s.co_sie_zmienilo}</div>
          <div><div className="text-xs text-neutral-500">Fakty</div>{s.fakty} <span className="text-neutral-400">({s.cena_czy_wartosc})</span></div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div><div className="font-semibold text-emerald-300">Argumenty za</div><ul className="list-disc pl-5">{(s.argumenty_za || []).map((x, i) => <li key={i}>{x}</li>)}{!s.argumenty_za?.length && <li className="text-neutral-500">brak w danych</li>}</ul></div>
            <div><div className="font-semibold text-red-300">Argumenty przeciw</div><ul className="list-disc pl-5">{(s.argumenty_przeciw || []).map((x, i) => <li key={i}>{x}</li>)}{!s.argumenty_przeciw?.length && <li className="text-neutral-500">brak w danych</li>}</ul></div>
          </div>
          <div>Czy dane wystarczają do racjonalnej decyzji: <b className={ENOUGH[s.czy_dane_wystarczaja || ""] || ""}>{s.czy_dane_wystarczaja}</b>
            {s.brakujace_dane && <div className="text-amber-300">Brakuje: {s.brakujace_dane}</div>}</div>
        </div>
      ) : <p className="mt-4 text-sm text-neutral-500">Brak zweryfikowanych danych: argumenty za i przeciw pojawią się po najbliższej odprawie z analizą AI. Na żądanie: napisz do bota /decyzja {ticker}.</p>}
      <div className="mt-4 text-sm">
        <div className="text-xs text-neutral-500">Nadchodzące wydarzenia</div>
        {events.length ? <ul>{events.map((e, i) => <li key={i}>{plTime(e.date)} – {e.title}{!e.confirmed && <span className="text-amber-400"> (niepotwierdzone)</span>}</li>)}</ul> : <span className="text-neutral-500">brak w kalendarzu</span>}
      </div>
      <div className="mt-3 text-sm">
        <div className="text-xs text-neutral-500">Dokumenty źródłowe (SEC)</div>
        {c.identity.filings?.length ? <ul>{c.identity.filings.slice(0, 4).map((f, i) => <li key={i}><a className="text-sky-400 underline" href={f.url} target="_blank" rel="noreferrer">{f.date} · {f.form}</a> <span className="text-neutral-500">{f.opis}</span></li>)}</ul> : <span className="text-neutral-500">brak</span>}
      </div>
      <p className="mt-3 flex flex-wrap gap-x-4 text-sm">
        <Link className="text-sky-400" href={`/wykres/?t=${ticker}`}>Wykres →</Link>
        <Link className="text-sky-400" href={`/wycena/?t=${ticker}`}>Wycena i scenariusze →</Link>
        <Link className="text-sky-400" href="/kalkulator/">Koszty transakcji →</Link>
        <Link className="text-sky-400" href="/portfel/">Scenariusze strat w portfelu →</Link>
      </p>
      <Src>Alternatywą zawsze jest pozostanie w gotówce. Agent nie zna Twojego portfela ani horyzontu (są zapisane tylko w tej przeglądarce) – uwzględnij je sam w liście kontrolnej poniżej.</Src>
    </Card>
  );
}
