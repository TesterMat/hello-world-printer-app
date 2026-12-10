"use client";
import Link from "next/link";
import { Badge, Card, Details, NoData, Page, Src, Stat } from "@/components/ui";
import { useEffect, useState } from "react";
import { CapitalRow } from "@/components/capital";
import { LiveCard } from "@/components/live";
import { MorningCard } from "@/components/morning";
import { EvidenceList, VerdictBadge } from "@/components/value";
import { num, pct, plTime, tone, useData } from "@/lib/data";
import { useRadar } from "@/lib/radar";
import { deviationText, userValue, verdictFor } from "@/lib/verdict";

const KEY = ["ANT", "^GSPC", "^IXIC", "^VIX", "USDPLN=X", "^TNX"];

export default function Today() {
  const { data } = useData();
  const b = data?.briefings?.[0];
  const now = new Date().toISOString();
  const upcoming = (data?.calendar || []).filter((e) => e.date >= now).slice(0, 4);
  const { data: radar } = useRadar();
  const tickers = (data?.companies || []).map((c) => c.ticker);
  const [mine, setMine] = useState<Record<string, number | null>>({});
  const tkey = tickers.join(",");
  useEffect(() => { setMine(Object.fromEntries(tkey.split(",").filter(Boolean).map((t) => [t, userValue(t)]))); }, [tkey]);
  const verdicts = tickers.map((t) => verdictFor(t, data, radar, mine[t] ?? null));
  return (
    <Page title="Pulpit">
      <CapitalRow data={data} />
      <LiveCard />
      <MorningCard data={data} />
      <Card title="Wartość czy emocje?">
        <p className="mb-3 text-xs text-neutral-400">Najważniejsze pytanie: czy zmieniła się wartość przedsiębiorstwa, czy tylko emocje ludzi, którzy handlują jego akcjami?</p>
        {verdicts.length ? (
          <ul className="divide-y divide-neutral-800">
            {verdicts.map((v) => (
              <li key={v.ticker} className="py-3">
                <div className="flex items-center justify-between gap-2">
                  <Link href={`/wycena/?t=${v.ticker}`} className="font-semibold">{v.ticker}</Link>
                  <span className="flex items-center gap-3"><Link href={`/wykres/?t=${v.ticker}`} className="text-xs text-sky-400">wykres →</Link><VerdictBadge v={v.verdict} /></span>
                </div>
                <div className="mt-1 grid grid-cols-3 gap-2 text-xs tabular-nums">
                  <div><div className="text-neutral-500">Cena</div>{num(v.price)} <span className={tone(v.change)}>{pct(v.change, 1)}</span></div>
                  <div><div className="text-neutral-500">Szacowana wartość</div>{v.value ? num(v.value) : <Link className="text-sky-400" href={`/wycena/?t=${v.ticker}`}>ustaw →</Link>}</div>
                  <div><div className="text-neutral-500">Cena vs wartość</div><span className={v.deviation == null ? "" : v.deviation > 0 ? "text-red-400" : "text-emerald-400"}>{deviationText(v.deviation)}</span></div>
                </div>
                <p className="mt-1 text-sm">{v.headline}</p>
                <Details summary="Dlaczego tak uważamy?">
                  <p>{v.explanation}</p>
                  <EvidenceList v={v} />
                  <p className="text-neutral-500">Wycena: {v.valueSource}.</p>
                </Details>
              </li>
            ))}
          </ul>
        ) : <NoData what="lista obserwowanych spółek" />}
        <Src>Ocena łączy ruch kursu z ostatnich sesji z analizą wiadomości i wypowiedzi z 48 h (RADAR, skaner). To wskazówka do sprawdzenia, nie pewność ani rekomendacja.</Src>
      </Card>

      <Card title="Co muszę dzisiaj wiedzieć?" right={b && <Src>{b.title}, {plTime(b.time)}</Src>}>
        {b?.content ? (
          <ol className="list-decimal space-y-2 pl-5 text-sm leading-relaxed">
            {b.content.co_musze_wiedziec.slice(0, 5).map((x, i) => <li key={i}>{x}</li>)}
          </ol>
        ) : b ? <pre className="whitespace-pre-wrap text-sm">{b.text}</pre>
          : <NoData what="pierwsza odprawa pojawi się o najbliższej godzinie raportu (08:00, 13:00, 15:15, 16:00, 22:15)" />}
        {b?.content && (
          <>
            <Details summary="Czynniki wzrostowe i spadkowe">
              <ul className="space-y-1">{b.content.czynniki_wzrostowe.map((x, i) => <li key={i} className="text-emerald-300">▲ {x}</li>)}</ul>
              <ul className="space-y-1">{b.content.czynniki_spadkowe.map((x, i) => <li key={i} className="text-red-300">▼ {x}</li>)}</ul>
            </Details>
            <Details summary="Trzy scenariusze">
              {b.content.scenariusze.map((s, i) => (
                <div key={i}><b>{s.nazwa}:</b> {s.opis} <span className="text-neutral-400">Potwierdzi go: {s.co_by_go_potwierdzilo}</span></div>
              ))}
            </Details>
            <Details summary="Ryzyka i czego jeszcze nie wiemy">
              <ul className="list-disc pl-5">{b.content.najwieksze_ryzyka.map((x, i) => <li key={i}>{x}</li>)}</ul>
              <ul className="list-disc pl-5 text-amber-300">{b.content.brakujace_informacje.map((x, i) => <li key={i}>{x}</li>)}</ul>
            </Details>
            <Details summary="Pełna odprawa">
              <pre className="whitespace-pre-wrap font-sans">{b.text}</pre>
            </Details>
          </>
        )}
      </Card>

      <Card title="Rynek">
        {data && Object.keys(data.quotes).length ? (
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            {KEY.filter((t) => data.quotes[t]).map((t) => {
              const q = data.quotes[t];
              return <Stat key={t} label={q.name} value={num(q.price)} sub={<span className={tone(q.change_pct)}>{pct(q.change_pct)} d/d</span>} />;
            })}
          </div>
        ) : <NoData what="notowania" />}
        <div className="mt-2"><Src>Źródło: Yahoo Finance, dane opóźnione. Nie są to kursy czasu rzeczywistego.</Src></div>
      </Card>

      <Card title="Najbliższe wydarzenia" right={<Link className="text-sm text-sky-400" href="/kalendarz/">Kalendarz →</Link>}>
        {upcoming.length ? (
          <ul className="space-y-2 text-sm">
            {upcoming.map((e, i) => (
              <li key={i} className="flex justify-between gap-2">
                <span>{e.title}</span>
                <span className="shrink-0 tabular-nums text-neutral-400">{plTime(e.date)}</span>
              </li>
            ))}
          </ul>
        ) : <NoData what="kalendarz" />}
      </Card>

      <Card title="Ostatnie alerty" right={<Link className="text-sm text-sky-400" href="/alerty/">Wszystkie →</Link>}>
        {data?.alerts?.length ? (
          <ul className="space-y-3 text-sm">
            {data.alerts.slice(0, 3).map((a, i) => (
              <li key={i}>
                <div className="text-xs text-neutral-500">{plTime(a.time)}</div>
                {a.signal ? a.signal.co_sie_wydarzylo : a.text.split("\n").slice(1, 3).join(" ")}
              </li>
            ))}
          </ul>
        ) : <p className="text-sm text-neutral-400">Brak alertów – nic istotnego się nie wydarzyło.</p>}
      </Card>

      {data && (
        <Card title="Stan źródeł danych">
          <ul className="space-y-1 text-xs">
            {Object.entries(data.meta.sources).map(([k, v]) => (
              <li key={k} className="flex justify-between gap-2"><span>{k}</span>
                <Badge kind={v.startsWith("OK") ? "ok" : "bad"}>{v.slice(0, 60)}</Badge></li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-neutral-500">{data.meta.zasada} Materiał informacyjny – nie rekomendacja inwestycyjna. Ostateczna decyzja należy do Ciebie.</p>
        </Card>
      )}
    </Page>
  );
}
