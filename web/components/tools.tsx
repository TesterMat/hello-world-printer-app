"use client";
import { Card, Src } from "@/components/ui";
import { Num } from "@/components/fields";
import { num, useStored } from "@/lib/data";
import { aboveMarket, indexDemand, lockupSupply, recovery, tranches, type Tranche } from "@/lib/tools";

export function TrancheCalc({ usdpln }: { usdpln: number }) {
  const [list, setList] = useStored<Tranche[]>("transze", [{ price: 0, amount: 0 }, { price: 0, amount: 0 }, { price: 0, amount: 0 }]);
  const [target, setTarget] = useStored<number>("transze-cel", 0);
  const r = tranches(list);
  const upd = (i: number, patch: Partial<Tranche>) => setList(list.map((t, j) => (j === i ? { ...t, ...patch } : t)));
  let cumS = 0, cumI = 0;
  return (
    <Card title="Zakup w transzach">
      <p className="mb-2 text-xs text-neutral-400">Ty ustalasz poziomy cen i kwoty. Przed każdą kolejną transzą sprawdź ponownie fundamenty – tańsza cena nie zawsze oznacza okazję.</p>
      {list.map((t, i) => {
        if (t.price > 0 && t.amount > 0) { cumS += t.amount / t.price; cumI += t.amount; }
        return (
          <div key={i} className="mb-2 grid grid-cols-[1fr_1fr_auto] items-end gap-2">
            <Num label={`Transza ${i + 1}: cena (USD)`} v={t.price} on={(x) => upd(i, { price: x })} />
            <Num label="Kwota (USD)" v={t.amount} on={(x) => upd(i, { amount: x })} />
            <div className="pb-2 text-xs tabular-nums text-neutral-400">śr. {cumS ? num(cumI / cumS) : "—"}</div>
          </div>
        );
      })}
      <div className="flex gap-3 text-xs">
        <button className="text-sky-400" onClick={() => setList([...list, { price: 0, amount: 0 }])}>+ transza</button>
        {list.length > 1 && <button className="text-red-400" onClick={() => setList(list.slice(0, -1))}>− usuń ostatnią</button>}
      </div>
      {r.shares > 0 && (
        <div className="mt-3 space-y-1 text-sm tabular-nums">
          <p>Łącznie <b>{num(r.shares, 4)}</b> akcji za <b>{num(r.invested, 0)} USD</b>{usdpln > 0 && ` (≈ ${num(r.invested * usdpln, 0)} zł)`}, średnia cena <b>{num(r.avg)} USD</b>.</p>
          <Num label="Sprawdź wynik przy cenie (USD)" v={target} on={setTarget} />
          {target > 0 && <p className={target >= r.avg ? "text-emerald-400" : "text-red-400"}>Przy {num(target)} USD: {num((target - r.avg) * r.shares, 0)} USD ({num((target / r.avg - 1) * 100, 1)}%), przed kosztami i podatkiem.</p>}
        </div>
      )}
    </Card>
  );
}

export function SupplyDemandCalc() {
  const [c, setC] = useStored("podaz-popyt", { unlock: 0, sell: 15, aum: 0, weight: 0, price: 0, existing: 0, volume: 0 });
  const s = (k: keyof typeof c) => (v: number) => setC({ ...c, [k]: v });
  const supply = lockupSupply(c.unlock, c.sell / 100);
  const demand = c.price > 0 ? indexDemand(c.aum, c.weight / 100, c.existing, c.price) : NaN;
  return (
    <Card title="Podaż i popyt: lock-up i indeks">
      <div className="grid grid-cols-2 gap-3">
        <Num label="Odblokowane akcje (mln)" v={c.unlock} on={s("unlock")} />
        <Num label="Zakładany udział sprzedaży (%)" v={c.sell} on={s("sell")} />
        <Num label="Aktywa funduszy śledzących indeks (mld USD)" v={c.aum} on={s("aum")} />
        <Num label="Waga spółki w indeksie (%)" v={c.weight} on={s("weight")} />
        <Num label="Cena akcji (USD)" v={c.price} on={s("price")} />
        <Num label="Istniejąca ekspozycja funduszy (mln USD)" v={c.existing} on={s("existing")} />
        <Num label="Średni dzienny wolumen (mln akcji)" v={c.volume} on={s("volume")} />
      </div>
      <div className="mt-3 grid grid-cols-2 gap-3 text-sm tabular-nums">
        <div><div className="text-xs text-neutral-400">Potencjalna sprzedaż</div><b className="text-red-400">{c.unlock ? `${num(supply)} mln akcji` : "—"}</b></div>
        <div><div className="text-xs text-neutral-400">Modelowany popyt netto</div><b className="text-emerald-400">{Number.isFinite(demand) && c.aum ? `${num(demand)} mln akcji` : "—"}</b></div>
        <div><div className="text-xs text-neutral-400">Różnica (popyt − podaż)</div><b>{Number.isFinite(demand) && c.unlock && c.aum ? `${num(demand - supply)} mln` : "—"}</b></div>
        <div><div className="text-xs text-neutral-400">Podaż vs dzienny wolumen</div><b>{c.volume > 0 && c.unlock ? `${num(supply / c.volume, 1)}× dziennego obrotu` : "—"}</b></div>
      </div>
      <p className="mt-3 text-xs text-amber-300">Liczby wpisujesz sam – z prospektu (424B4 w zakładce Spółki) i komunikatów operatora indeksu. Odblokowanie akcji nie oznacza ich sprzedaży, a wejście do indeksu nie gwarantuje wzrostu ceny.</p>
      <Src>Popyt = (aktywa × waga − istniejąca ekspozycja) / cena. Podaż = odblokowane akcje × udział sprzedaży.</Src>
    </Card>
  );
}

export function CompetenceCalc() {
  const [c, setC] = useStored("ponad-rynek", { base: 0, growth: 0, actual: 0 });
  const s = (k: keyof typeof c) => (v: number) => setC({ ...c, [k]: v });
  const r = aboveMarket(c.base, c.growth / 100, c.actual);
  const ok = c.base > 0 && c.actual > 0;
  const max = Math.max(1, c.base, c.actual, r.expected);
  const bar = (v: number, color: string, label: string) => (
    <div><div className="flex justify-between text-xs"><span>{label}</span><b>{num(v, 0)}</b></div>
      <div className="h-2 rounded-full bg-neutral-800"><div className={`h-2 rounded-full ${color}`} style={{ width: `${Math.max(0, Math.min(100, (v / max) * 100))}%` }} /></div></div>
  );
  return (
    <Card title="Czy firma naprawdę stała się lepsza?">
      <p className="mb-2 text-xs text-neutral-400">Przykład: sklep sprzedawał 100 telewizorów. Rynek urósł o 50%, więc sam z siebie „powinien” sprzedać 150. Jeśli sprzedał 300 – dopiero nadwyżka 150 może świadczyć o przewadze firmy.</p>
      <div className="grid grid-cols-3 gap-3">
        <Num label="Wynik początkowy" v={c.base} on={s("base")} />
        <Num label="Wzrost rynku (%)" v={c.growth} on={s("growth")} />
        <Num label="Wynik rzeczywisty" v={c.actual} on={s("actual")} />
      </div>
      {ok && (
        <div className="mt-3 space-y-2">
          {bar(c.base, "bg-neutral-500", "Początkowy")}{bar(r.expected, "bg-amber-500", "Oczekiwany przy wzroście rynku")}{bar(c.actual, "bg-emerald-500", "Rzeczywisty")}
          <p className="text-sm">Z samego wzrostu rynku: <b>{num(r.fromMarket, 0)}</b>. Ponad rynek: <b className={r.excess >= 0 ? "text-emerald-400" : "text-red-400"}>{num(r.excess, 0)} ({num(r.excessPct * 100, 1)}%)</b>.</p>
        </div>
      )}
      <p className="mt-2 text-xs text-amber-300">Wynik ponad rynek nie dowodzi jeszcze kompetencji zarządu. Sprawdź przyczyny: ceny, przejęcia, marketing, marże, kurs walut.</p>
    </Card>
  );
}

export function RecoveryCalc() {
  const [c, setC] = useStored("odrobienie", { capital: 0, loss: 30 });
  return (
    <Card title="Ile trzeba zarobić, żeby odrobić stratę?">
      <Num label="Kapitał (PLN)" v={c.capital} on={(x) => setC({ ...c, capital: x })} />
      <label className="mt-3 block text-xs text-neutral-400">Strata: <b className="text-neutral-100">{c.loss}%</b>
        <input type="range" min={0} max={90} value={c.loss} onChange={(e) => setC({ ...c, loss: +e.target.value })} className="mt-1 w-full accent-sky-500" />
      </label>
      <div className="mt-2 grid grid-cols-2 gap-3 text-sm tabular-nums">
        <div><div className="text-xs text-neutral-400">Zostaje</div><b>{c.capital ? `${num(c.capital * (1 - c.loss / 100), 0)} zł` : "—"}</b></div>
        <div><div className="text-xs text-neutral-400">Potrzebny wzrost</div><b className="text-amber-300">{num(recovery(c.loss / 100) * 100)}%</b></div>
      </div>
    </Card>
  );
}
