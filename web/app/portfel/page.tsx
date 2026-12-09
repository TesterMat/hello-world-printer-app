"use client";
import { Badge, Card, Details, Page, Src, Stat } from "@/components/ui";
import { Num } from "@/components/fields";
import { num, pct, useData, useStored } from "@/lib/data";
import { EMPTY_PORTFOLIO, portfolioValue, recovery, type Portfolio, type Position } from "@/lib/tools";

const LOSSES = [5, 10, 20, 30, 50];

export default function PortfolioPage() {
  const { data } = useData();
  const [p, setP] = useStored<Portfolio>("portfel", EMPTY_PORTFOLIO);
  const usdpln = data?.quotes?.["USDPLN=X"]?.price || 0;
  const v = portfolioValue(p, (t) => data?.quotes?.[t]?.price ?? null, usdpln);
  const setPos = (i: number, patch: Partial<Position>) => setP({ ...p, positions: p.positions.map((x, j) => (j === i ? { ...x, ...patch } : x)) });
  const hasUsd = p.cashUsd > 0 || p.positions.some((x) => x.currency === "USD");
  const tooBig = v.rows.filter((r) => r.share * 100 > p.maxPositionPct);
  return (
    <Page title="Portfel i ochrona kapitału">
      {hasUsd && !usdpln && <Card><p className="text-sm text-amber-300">Brak kursu USD/PLN – wartości w dolarach nie da się przeliczyć. Poczekaj na odświeżenie danych.</p></Card>}
      <Card title="Stan portfela">
        <div className="grid grid-cols-2 gap-4">
          <Stat label="Wartość łącznie" value={`${num(v.total, 0)} zł`} />
          <Stat label="Gotówka" value={`${num(v.cash, 0)} zł`} />
          <Stat label="Ekspozycja na akcje" value={pct(v.exposure * 100, 1).replace("+", "")} cls={v.exposure > 0.8 ? "text-amber-300" : ""} />
          <Stat label="Ekspozycja na dolara" value={pct(v.usdShare * 100, 1).replace("+", "")} />
        </div>
        {tooBig.map((r) => (
          <p key={r.ticker} className="mt-3 text-sm text-red-300">⚠️ {r.ticker} to {num(r.share * 100, 1)}% portfela – więcej niż Twój limit {p.maxPositionPct}% na jedną pozycję.</p>
        ))}
        <div className="mt-2"><Src>Ceny: Yahoo Finance (opóźnione). Dane portfela zostają wyłącznie na tym urządzeniu – nie trafiają na serwer.</Src></div>
      </Card>

      <Card title="Gotówka i limity">
        <div className="grid grid-cols-2 gap-3">
          <Num label="Gotówka PLN" v={p.cashPln} on={(x) => setP({ ...p, cashPln: x })} />
          <Num label="Gotówka USD" v={p.cashUsd} on={(x) => setP({ ...p, cashUsd: x })} />
          <Num label="Maks. jedna pozycja (% portfela)" v={p.maxPositionPct} on={(x) => setP({ ...p, maxPositionPct: x })} />
          <Num label="Maks. akceptowana strata portfela (%)" v={p.maxLossPct} on={(x) => setP({ ...p, maxLossPct: x })} />
        </div>
      </Card>

      <Card title="Pozycje">
        {p.positions.map((x, i) => {
          const r = v.rows.find((y) => y.ticker === x.ticker && y.qty === x.qty);
          return (
            <div key={i} className="mb-3 border-b border-neutral-800 pb-3">
              <div className="grid grid-cols-4 gap-2">
                <label className="block text-xs text-neutral-400">Ticker
                  <input value={x.ticker} onChange={(e) => setPos(i, { ticker: e.target.value.toUpperCase().trim() })} className="mt-1 text-neutral-100" />
                </label>
                <Num label="Liczba akcji" v={x.qty} on={(q) => setPos(i, { qty: q })} />
                <Num label="Średnia cena" v={x.avg} on={(a) => setPos(i, { avg: a })} />
                <label className="block text-xs text-neutral-400">Waluta
                  <select value={x.currency} onChange={(e) => setPos(i, { currency: e.target.value as "USD" | "PLN" })} className="mt-1"><option>USD</option><option>PLN</option></select>
                </label>
              </div>
              {r && (
                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs tabular-nums">
                  <span>Wartość {num(r.value, 0)} zł ({num(r.share * 100, 1)}%)</span>
                  <span className={r.pnl >= 0 ? "text-emerald-400" : "text-red-400"}>wynik {num(r.pnl, 0)} zł</span>
                  {r.stale && <Badge kind="warn">brak aktualnej ceny – liczone po cenie zakupu</Badge>}
                  <button className="ml-auto text-red-400" onClick={() => setP({ ...p, positions: p.positions.filter((_, j) => j !== i) })}>usuń</button>
                </div>
              )}
            </div>
          );
        })}
        <button className="rounded-lg bg-neutral-800 px-3 py-1 text-sm text-sky-300" onClick={() => setP({ ...p, positions: [...p.positions, { ticker: "", qty: 0, avg: 0, currency: "USD" }] })}>+ Dodaj pozycję</button>
        <p className="mt-2 text-xs text-neutral-500">Aktualną cenę mamy tylko dla instrumentów śledzonych przez agenta (lista obserwowanych, indeksy, ETF-y sektorowe).</p>
      </Card>

      <Card title="Co, jeśli akcje spadną?">
        <table className="w-full text-sm tabular-nums">
          <thead className="text-xs text-neutral-400"><tr><th className="text-left">Spadek akcji</th><th className="text-right">Strata</th><th className="text-right">Portfel po</th><th className="text-right">Strata portfela</th></tr></thead>
          <tbody>{LOSSES.map((l) => {
            const loss = v.invested * l / 100, share = v.total ? loss / v.total * 100 : 0;
            return (
              <tr key={l} className="border-t border-neutral-800">
                <td className="py-1">−{l}%</td><td className="text-right text-red-400">−{num(loss, 0)} zł</td><td className="text-right">{num(v.total - loss, 0)} zł</td>
                <td className={`text-right ${share > p.maxLossPct ? "font-semibold text-red-400" : ""}`}>−{num(share, 1)}%{share > p.maxLossPct ? " ⚠️" : ""}</td>
              </tr>
            );
          })}</tbody>
        </table>
        <p className="mt-2 text-xs text-neutral-400">⚠️ = scenariusz przekracza Twój limit straty {p.maxLossPct}%. Założenie uproszczone: wszystkie akcje spadają jednocześnie, kurs walut bez zmian.</p>
        <Details summary="Dlaczego strata boli bardziej, niż wygląda?">
          <table className="w-full text-xs tabular-nums">
            <thead className="text-neutral-400"><tr><th className="text-left">Strata</th><th className="text-right">Wzrost potrzebny do odrobienia</th></tr></thead>
            <tbody>{[10, 20, 30, 50, 70].map((l) => <tr key={l} className="border-t border-neutral-800"><td>{l}%</td><td className="text-right">{num(recovery(l / 100) * 100)}%</td></tr>)}</tbody>
          </table>
          <p>Po stracie 50% trzeba zarobić 100%, żeby wrócić do punktu wyjścia. Dlatego ochrona kapitału jest ważniejsza niż pogoń za zyskiem.</p>
        </Details>
      </Card>
      <p className="text-xs text-neutral-500">Aplikacja nie łączy się z brokerem i nie wykonuje transakcji. Pozycje wpisujesz ręcznie.</p>
    </Page>
  );
}
