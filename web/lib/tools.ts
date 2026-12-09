// Deterministyczne wzory ze specyfikacji (rozdz. 33). Bez AI, bez danych zewnętrznych.

/** Wzrost potrzebny do odrobienia straty L (ułamek): L / (1 − L). */
export const recovery = (loss: number) => (loss >= 1 ? Infinity : loss / (1 - loss));

/** Podaż po lock-upie (mln akcji) = odblokowane akcje × zakładany udział sprzedaży. */
export const lockupSupply = (unlockedM: number, sellShare: number) => unlockedM * sellShare;

/** Modelowany popyt indeksowy netto (mln akcji) = (AUM × waga − istniejąca ekspozycja) / cena. */
export const indexDemand = (aumBn: number, weight: number, existingM: number, price: number) =>
  (aumBn * 1000 * weight - existingM) / price;

/** Wynik oczekiwany przy samym wzroście rynku i wynik ponad benchmark. */
export function aboveMarket(base: number, marketGrowth: number, actual: number) {
  const expected = base * (1 + marketGrowth);
  return { expected, fromMarket: expected - base, excess: actual - expected,
    excessPct: expected ? actual / expected - 1 : NaN };
}

/** Wzrost realny = (1 + nominalny) / (1 + inflacja) − 1. */
export const realGrowth = (nominal: number, inflation: number) => (1 + nominal) / (1 + inflation) - 1;

export type Tranche = { price: number; amount: number };
/** Transze kupna: łączna liczba akcji, średnia cena, zaangażowany kapitał (w walucie ceny). */
export function tranches(list: Tranche[]) {
  const ok = list.filter((t) => t.price > 0 && t.amount > 0);
  const shares = ok.reduce((s, t) => s + t.amount / t.price, 0);
  const invested = ok.reduce((s, t) => s + t.amount, 0);
  return { shares, invested, avg: shares ? invested / shares : NaN };
}

export type Position = { ticker: string; qty: number; avg: number; currency: "USD" | "PLN" };
export type Portfolio = { cashPln: number; cashUsd: number; positions: Position[]; maxPositionPct: number; maxLossPct: number };
export const EMPTY_PORTFOLIO: Portfolio = { cashPln: 0, cashUsd: 0, positions: [], maxPositionPct: 20, maxLossPct: 15 };

/** Wycena portfela w PLN. Pozycje bez aktualnej ceny są liczone po średniej cenie zakupu i oznaczane. */
export function portfolioValue(p: Portfolio, price: (t: string) => number | null, usdpln: number) {
  const rows = p.positions.filter((x) => x.qty > 0).map((x) => {
    const px = price(x.ticker);
    const fx = x.currency === "USD" ? usdpln : 1;
    const value = x.qty * (px ?? x.avg) * fx;
    const cost = x.qty * x.avg * fx;
    return { ...x, px, stale: px == null, value, cost, pnl: value - cost };
  });
  const cash = p.cashPln + p.cashUsd * usdpln;
  const invested = rows.reduce((s, r) => s + r.value, 0);
  const total = cash + invested;
  const usdExposure = p.cashUsd * usdpln + rows.filter((r) => r.currency === "USD").reduce((s, r) => s + r.value, 0);
  return { rows: rows.map((r) => ({ ...r, share: total ? r.value / total : 0 })), cash, invested, total,
    exposure: total ? invested / total : 0, usdShare: total ? usdExposure / total : 0 };
}

/** Uproszczony wpływ kontraktu na wartość: równe roczne przychody, zysk operacyjny po podatku jako
 *  przybliżenie przepływów, zdyskontowany i pomniejszony o dodatkowe inwestycje. Kwoty w mld USD, akcje w mln. */
export function contractValue(c: { value: number; years: number; margin: number; tax: number; discount: number; capex: number; sharesM: number }) {
  const revenue = c.value / c.years;
  const operating = revenue * c.margin;
  const afterTax = operating * (1 - c.tax);
  const factor = c.discount === 0 ? c.years : (1 - Math.pow(1 + c.discount, -c.years)) / c.discount;
  const npv = afterTax * factor - c.capex;
  return { revenue, operating, afterTax, npv, perShare: c.sharesM > 0 ? (npv * 1000) / c.sharesM : NaN };
}
