"use client";
import { Pills } from "@/components/fields";
import { CompetenceCalc, ContractCalc, RealGrowthCalc, RecoveryCalc, SupplyDemandCalc, TrancheCalc } from "@/components/tools";
import { Card, Page, Src } from "@/components/ui";
import { num, useData, useStored } from "@/lib/data";

type Cfg = { price: number; amountPln: number; usdpln: number; commission: number; fxSpread: number; tax: number; account: "PLN" | "USD" };
const TOOLS = ["Transakcja", "Transze", "Kontrakt", "Podaż i popyt", "Ponad rynek", "Wzrost realny", "Odrobienie straty"] as const;
const DEF: Cfg = { price: 0, amountPln: 10000, usdpln: 0, commission: 0, fxSpread: 0.5, tax: 19, account: "PLN" };

function calc(c: Cfg, account: "PLN" | "USD") {
  const fx = account === "PLN" ? c.fxSpread / 100 : 0;
  const comm = c.commission / 100;
  const usd = c.amountPln / (c.usdpln * (1 + fx));
  const shares = (usd * (1 - comm)) / c.price;
  const plnAt = (s: number) => shares * s * (1 - comm) * c.usdpln * (1 - fx);
  const priceFor = (profitPln: number) => (c.amountPln + profitPln) / (shares * (1 - comm) * c.usdpln * (1 - fx));
  return { shares, plnAt, priceFor, breakeven: priceFor(0) };
}

function F({ label, v, on, step = "any" }: { label: string; v: number; on: (x: number) => void; step?: string }) {
  return (
    <label className="block text-xs text-neutral-400">{label}
      <input type="number" inputMode="decimal" step={step} value={v || ""} onChange={(e) => on(parseFloat(e.target.value) || 0)} className="mt-1 text-lg text-neutral-100" />
    </label>
  );
}

export default function Calculator() {
  const { data } = useData();
  const [c, setC] = useStored<Cfg>("kalkulator", DEF);
  const [tool, setTool] = useStored<(typeof TOOLS)[number]>("kalkulator-tab", "Transakcja");
  const usdpln = c.usdpln || data?.quotes["USDPLN=X"]?.price || 0;
  const cfg = { ...c, usdpln };
  const ok = cfg.price > 0 && cfg.amountPln > 0 && usdpln > 0;
  const r = ok ? calc(cfg, cfg.account) : null;
  const alt = ok ? calc(cfg, cfg.account === "PLN" ? "USD" : "PLN") : null;
  const set = (k: keyof Cfg) => (v: number) => setC({ ...c, [k]: v });
  return (
    <Page title="Kalkulatory">
      <Pills items={TOOLS} value={tool} on={setTool} />
      {tool === "Transze" && <TrancheCalc usdpln={usdpln} />}
      {tool === "Podaż i popyt" && <SupplyDemandCalc />}
      {tool === "Kontrakt" && <ContractCalc />}
      {tool === "Ponad rynek" && <CompetenceCalc />}
      {tool === "Wzrost realny" && <RealGrowthCalc />}
      {tool === "Odrobienie straty" && <RecoveryCalc />}
      {tool === "Transakcja" && <Card>
        <div className="grid grid-cols-2 gap-3">
          <F label="Cena zakupu (USD)" v={c.price} on={set("price")} />
          <F label="Kwota inwestycji (PLN)" v={c.amountPln} on={set("amountPln")} />
          <F label={`Kurs USD/PLN${data?.quotes["USDPLN=X"] ? " (pusty = rynkowy)" : ""}`} v={c.usdpln} on={set("usdpln")} />
          <label className="block text-xs text-neutral-400">Waluta rachunku
            <select value={c.account} onChange={(e) => setC({ ...c, account: e.target.value as "PLN" | "USD" })} className="mt-1 text-lg">
              <option>PLN</option><option>USD</option>
            </select>
          </label>
          <F label="Prowizja brokera (% za transakcję)" v={c.commission} on={set("commission")} />
          <F label="Spread przewalutowania (%)" v={c.fxSpread} on={set("fxSpread")} />
        </div>
        <Src>Warunki brokera (np. XTB) wpisz według aktualnej tabeli opłat – nie zakładamy stawek. Kurs USD/PLN: {num(usdpln, 4)}.</Src>
      </Card>}
      {tool === "Transakcja" && r && alt && (
        <>
          <Card title="Wynik">
            <p className="text-sm">Kupisz ok. <b>{num(r.shares, 4)}</b> akcji. Próg rentowności po kosztach: <b className="text-lg">{num(r.breakeven)} USD</b> ({num((r.breakeven / cfg.price - 1) * 100)}% powyżej ceny zakupu).</p>
            <table className="mt-3 w-full text-sm tabular-nums">
              <thead className="text-xs text-neutral-400"><tr><th className="text-left">Zmiana</th><th>Cena</th><th>Zysk/strata PLN</th><th>w USD</th></tr></thead>
              <tbody>
                {[10, 5, 3, 2, 1, -1, -2, -3, -5, -10].map((p) => {
                  const s = cfg.price * (1 + p / 100), pl = r.plnAt(s) - cfg.amountPln;
                  return (
                    <tr key={p} className={p > 0 ? "text-emerald-400" : "text-red-400"}>
                      <td>{p > 0 ? "+" : ""}{p}%</td><td className="text-center">{num(s)}</td>
                      <td className="text-center">{num(pl, 0)} zł</td><td className="text-center">{num(pl / usdpln, 0)} $</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Card>
          <Card title="Ile musi wzrosnąć, żebym zarobił…">
            <ul className="space-y-1 text-sm tabular-nums">
              {[500, 1000, 2000, 5000].map((x) => {
                const p = r.priceFor(x);
                return <li key={x} className="flex justify-between"><span>{x} zł (przed podatkiem)</span><span>{num(p)} USD ({num((p / cfg.price - 1) * 100)}%)</span></li>;
              })}
            </ul>
            <p className="mt-2 text-xs text-neutral-400">Podatek Belki (orientacyjnie {c.tax}% od zysku, rozliczany rocznie w PIT-38): od zysku 1000 zł ≈ {num(1000 * c.tax / 100, 0)} zł.</p>
          </Card>
          <Card title="Rachunek PLN czy USD?">
            <p className="text-sm">Próg rentowności na rachunku {cfg.account}: <b>{num(r.breakeven)} USD</b>; na rachunku {cfg.account === "PLN" ? "USD" : "PLN"}: <b>{num(alt.breakeven)} USD</b>.
              {" "}Różnica wynika z podwójnego przewalutowania (przy zakupie i sprzedaży) na rachunku PLN.</p>
            <p className="mt-2 text-xs text-neutral-400">Pamiętaj: wynik w złotówkach zależy też od zmiany kursu USD/PLN w czasie trzymania akcji.</p>
          </Card>
        </>
      )}
    </Page>
  );
}
