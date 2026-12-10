"use client";
import { useState } from "react";
import { Badge, Card, NoData, Page, Src } from "@/components/ui";
import { plTime, useData } from "@/lib/data";
import { downloadIcs, useRadar } from "@/lib/radar";

const RANGES = [["Dziś", 1], ["Tydzień", 7], ["Miesiąc", 31], ["Kwartał", 92], ["Rok", 366]] as const;
const TYPE_LABEL: Record<string, string> = { zapowiedz: "Zapowiedź (RADAR)", wlasne: "Twoje", fomc: "Fed", cpi: "Inflacja CPI", ppi: "Inflacja PPI", jobs: "Rynek pracy", gdp: "PKB", earnings: "Wyniki", ipo: "Debiut (IPO)" };

export default function Calendar() {
  const { data } = useData();
  const [days, setDays] = useState<number>(7);
  const now = new Date();
  const start = new Date(now); start.setHours(0, 0, 0, 0);
  const end = new Date(start.getTime() + days * 86400000);
  const { data: radar } = useRadar();
  const key = (e: { title: string; date: string }) => `${e.title}|${e.date.slice(0, 16)}`;
  const rmap = new Map((radar?.events || []).map((e) => [key(e), e]));
  const extra = (radar?.events || []).filter((e) => e.origin !== "kalendarz");
  const events = [...(data?.calendar || []), ...extra]
    .filter((e) => { const d = new Date(e.date); return d >= new Date(start.getTime() - (days === 1 ? 0 : 2 * 86400000)) && d < end; })
    .sort((a, b) => a.date.localeCompare(b.date));
  return (
    <Page title="Kalendarz">
      <div className="flex gap-2 overflow-x-auto">
        {RANGES.map(([l, d]) => (
          <button key={l} onClick={() => setDays(d)}
            className={`rounded-full px-3 py-1 text-sm ${days === d ? "bg-sky-600" : "bg-neutral-800"}`}>{l}</button>
        ))}
      </div>
      {!events.length && <Card><NoData what="brak wydarzeń w tym okresie lub źródło niedostępne" /></Card>}
      {events.map((e, i) => {
        const ex = data?.explainers?.[e.type];
        const re = rmap.get(key(e));
        const post = re ? radar?.post_analyses?.[re.id] : undefined;
        const past = new Date(e.date) < now;
        return (
          <Card key={i} title={e.title} right={<span className="shrink-0 text-sm tabular-nums text-neutral-300">{plTime(e.date)}</span>}>
            <div className="mb-2 flex flex-wrap gap-2">
              <Badge>{TYPE_LABEL[e.type] || e.type}</Badge>
              <Badge kind={e.confirmed ? "ok" : "warn"}>{e.confirmed ? "Termin oficjalny" : "Termin niepotwierdzony"}</Badge>
            </div>
            {e.note && <p className="mb-2 text-xs text-neutral-400">{e.note}</p>}
            {ex && (
              <dl className="space-y-2 text-sm">
                {([["Co się wydarzy?", ex.co], ["Dlaczego to ważne?", ex.dlaczego], ["Jak działa mechanizm?", ex.mechanizm],
                  ["Co może spowodować wzrost?", ex.wzrost], ["Co może spowodować spadek?", ex.spadek],
                  ["Czy może być już w cenie?", ex.w_cenie], ["Co obserwować po wydarzeniu?", ex.obserwuj]] as const).map(([q, a]) => (
                  <div key={q}><dt className="text-neutral-400">{q}</dt><dd>{a}</dd></div>
                ))}
              </dl>
            )}
            {post && (
              <div className="mt-3 rounded-lg bg-neutral-800 p-3 text-sm">
                <div className="mb-1 text-xs font-semibold text-sky-400">ANALIZA PO WYDARZENIU (AI, {plTime(post.time)})</div>
                <p><b>Co się wydarzyło:</b> {post.co_sie_wydarzylo}</p>
                {post.kluczowe_liczby.length > 0 && <ul className="list-disc pl-5">{post.kluczowe_liczby.map((x, j) => <li key={j}>{x}</li>)}</ul>}
                <p><b>Zgodność z wcześniejszymi deklaracjami:</b> {post.zgodnosc_z_wczesniejszymi_deklaracjami}</p>
                <p><b>Dlaczego ważne:</b> {post.dlaczego_wazne}</p>
                <p><b>Wartość czy nastroje:</b> {post.wartosc_czy_nastroje}</p>
                {post.do_potwierdzenia.length > 0 && <p className="text-amber-300">Do potwierdzenia: {post.do_potwierdzenia.join("; ")}</p>}
              </div>
            )}
            {past && !post && re && <p className="mt-2 text-xs text-neutral-500">Analiza po wydarzeniu pojawi się automatycznie (2–48 h po), gdy dostępne będą materiały źródłowe.</p>}
            {!past && (
              <button onClick={() => downloadIcs(e, 60)} className="mt-2 rounded-lg bg-neutral-800 px-3 py-1 text-xs text-sky-300">⏰ Przypomnienie w kalendarzu telefonu (.ics, 1 h przed)</button>
            )}
            <div className="mt-2"><Src>Źródło: <a className="underline" href={e.url} target="_blank" rel="noreferrer">{e.source}</a></Src></div>
          </Card>
        );
      })}
      <p className="text-xs text-neutral-500">Godziny w czasie polskim. Agent wysyła też przypomnienie (e-mail/Telegram) ok. 1 h przed wynikami, posiedzeniem Fed, zapowiedzianymi wywiadami i Twoimi wydarzeniami z pliku events.json. Lock-upy, zmiany indeksów i emisje: śledzone w dokumentach SEC (zakładka Spółki) i w alertach – nie wpisujemy niezweryfikowanych dat.</p>
    </Page>
  );
}
