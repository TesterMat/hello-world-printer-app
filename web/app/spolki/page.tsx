"use client";
import Link from "next/link";
import { Badge, Card, Details, NoData, Page, Src, Stat } from "@/components/ui";
import { big, num, pct, tone, useData } from "@/lib/data";

export default function Companies() {
  const { data } = useData();
  if (data && !data.companies.length) return <Page title="Obserwowane spółki"><Card><NoData what="spółki" /></Card></Page>;
  return (
    <Page title="Obserwowane spółki">
      {data?.companies.map((c) => {
        const f = c.fundamentals, id = c.identity, q = data.quotes[c.ticker];
        return (
          <Card key={c.ticker} title={`${c.name} (${c.ticker})`}
            right={<Badge kind={id.verified ? "ok" : "warn"}>{id.verified ? "Tożsamość zweryfikowana" : "Niezweryfikowana"}</Badge>}>
            <p className="mb-3 text-xs text-neutral-400">
              {id.status}{id.legal_name && ` · ${id.legal_name}`}{id.exchange && ` · ${id.exchange}`}{id.cik && ` · CIK ${id.cik}`}
            </p>
            {f.available ? (
              <>
                <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <Stat label="Kurs" value={num(f.price ?? q?.price)} sub={<span className={tone(q?.change_pct)}>{pct(q?.change_pct)} d/d</span>} />
                  <Stat label="Przed / po sesji" value={<span className="text-base">{num(f.pre_market)} / {num(f.post_market)}</span>} />
                  <Stat label="Kapitalizacja" value={big(f.market_cap)} sub="USD" />
                  <Stat label="Spread kupno/sprzedaż" value={f.spread_pct != null ? pct(f.spread_pct, 3).replace("+", "") : "—"} />
                  <Stat label="Wolumen / średni" value={<span className="text-base">{big(f.volume)} / {big(f.avg_volume)}</span>} />
                  <Stat label="Akcje / free float" value={<span className="text-base">{big(f.shares)} / {big(f.float_shares)}</span>} />
                  <Stat label="Przychody (12 mies.)" value={big(f.revenue)} sub={<span className={tone(f.revenue_growth)}>{f.revenue_growth != null ? pct(f.revenue_growth * 100, 1) + " r/r" : ""}</span>} />
                  <Stat label="Wolne przepływy (FCF)" value={big(f.fcf)} cls={tone(f.fcf)} />
                </div>
                <Details summary="Marże, zadłużenie, mnożniki, analitycy">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    <Stat label="Marża brutto" value={f.gross_margin != null ? pct(f.gross_margin * 100, 1).replace("+", "") : "—"} />
                    <Stat label="Marża operacyjna" value={f.operating_margin != null ? pct(f.operating_margin * 100, 1) : "—"} />
                    <Stat label="Marża netto" value={f.net_margin != null ? pct(f.net_margin * 100, 1) : "—"} />
                    <Stat label="Gotówka" value={big(f.cash)} />
                    <Stat label="Dług" value={big(f.debt)} />
                    <Stat label="ROE" value={f.roe != null ? pct(f.roe * 100, 1) : "—"} />
                    <Stat label="P/E" value={num(f.pe, 1)} />
                    <Stat label="EV/Przychody" value={num(f.ev_revenue, 1)} />
                    <Stat label="EV/EBITDA" value={num(f.ev_ebitda, 1)} />
                    <Stat label="Rekomendacja (średnia)" value={<span className="text-base">{f.analyst_rating || "—"}</span>} sub={f.analysts ? `${f.analysts} analityków` : ""} />
                    <Stat label="Średnia cena docelowa" value={num(f.target_mean)} />
                    <Stat label="Instytucje / insiderzy" value={<span className="text-base">{f.inst_pct != null ? pct(f.inst_pct * 100, 1).replace("+", "") : "—"} / {f.insider_pct != null ? pct(f.insider_pct * 100, 1).replace("+", "") : "—"}</span>} />
                  </div>
                </Details>
                {f.reverse_dcf?.wzrost_fcf_w_cenie != null && (
                  <p className="mt-3 rounded-lg bg-neutral-800 p-3 text-sm">
                    <b>Co rynek zakłada w cenie?</b> Przy stopie dyskontowej 10% obecna wycena wymaga wzrostu wolnych przepływów o ok.{" "}
                    <b>{pct(f.reverse_dcf.wzrost_fcf_w_cenie * 100, 1).replace("+", "")} rocznie przez 10 lat</b>.{" "}
                    <Link href={`/wycena/?t=${c.ticker}`} className="text-sky-400">Sprawdź w module wyceny →</Link>
                  </p>
                )}
                <div className="mt-2"><Src>{f.source}</Src></div>
              </>
            ) : <NoData what="dane finansowe" />}
            <Details summary={`Dokumenty SEC (${id.filings.length})`}>
              {id.filings.length ? (
                <ul className="space-y-1">
                  {id.filings.map((d, i) => (
                    <li key={i}><a className="underline" href={d.url} target="_blank" rel="noreferrer">{d.form}</a>{" "}
                      <span className="text-neutral-400">{d.date} – {d.opis}</span></li>
                  ))}
                </ul>
              ) : <NoData />}
              <Src>Formularz 4 = transakcje zarządu; 424B4/S-1 = prospekt (warunki lock-upu); 8-K = istotne zdarzenia.</Src>
            </Details>
            {(c.alerts.above || c.alerts.below) && (
              <p className="mt-2 text-xs text-neutral-400">Twoje progi alertów: {c.alerts.below ? `poniżej ${c.alerts.below}` : ""} {c.alerts.above ? `powyżej ${c.alerts.above}` : ""} USD</p>
            )}
          </Card>
        );
      })}
      <p className="text-xs text-neutral-500">Listę spółek i progi alertów zmienisz w pliku market_reporter/watchlist.json w repozytorium.</p>
    </Page>
  );
}
