"use client";
import { useState } from "react";
import { Badge, Card, NoData, Page, Src } from "@/components/ui";
import { plTime, useData } from "@/lib/data";

const RANGES = [["Dziś", 1], ["Tydzień", 7], ["Miesiąc", 31], ["Kwartał", 92], ["Rok", 366]] as const;
const TYPE_LABEL: Record<string, string> = { fomc: "Fed", cpi: "Inflacja CPI", ppi: "Inflacja PPI", jobs: "Rynek pracy", gdp: "PKB", earnings: "Wyniki" };

export default function Calendar() {
  const { data } = useData();
  const [days, setDays] = useState<number>(7);
  const now = new Date();
  const start = new Date(now); start.setHours(0, 0, 0, 0);
  const end = new Date(start.getTime() + days * 86400000);
  const events = (data?.calendar || []).filter((e) => { const d = new Date(e.date); return d >= start && d < end; });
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
            <div className="mt-2"><Src>Źródło: <a className="underline" href={e.url} target="_blank" rel="noreferrer">{e.source}</a></Src></div>
          </Card>
        );
      })}
      <p className="text-xs text-neutral-500">Godziny w czasie polskim. Lock-upy, zmiany indeksów i emisje: śledzone w dokumentach SEC (zakładka Spółki) i w alertach – nie wpisujemy niezweryfikowanych dat.</p>
    </Page>
  );
}
