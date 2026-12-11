/** Symulator wyniku po kosztach dla dowolnego zakresu cen. Niczego nie kupuje ani nie sprzedaje. */
export type Sim = {
  capital: number; buy: number; sell: number; fx: number; fxCost: number; commission: number; commissionMin: number;
  freeLimit: number; usedTurnover: number; spread: number; slippage: number; fractional: boolean;
};
export const SIM_DEFAULT: Sim = { capital: 10000, buy: 0, sell: 0, fx: 1, fxCost: 0, commission: 0, commissionMin: 0,
  freeLimit: 0, usedTurnover: 0, spread: 0, slippage: 0, fractional: true };

/** Prowizja od obrotu: darmowy limit miesięczny (0 = brak limitu, prowizja od całości). */
function fee(turnover: number, used: number, s: Sim) {
  const charged = s.freeLimit > 0 ? Math.max(0, Math.min(turnover, used + turnover - s.freeLimit)) : turnover;
  return charged > 0 && s.commission > 0 ? Math.max((charged * s.commission) / 100, s.commissionMin) : 0;
}

export function simulate(s: Sim, sellAt = s.sell) {
  const fx = s.fx > 0 ? s.fx : 1;
  const effBuy = s.buy * (1 + s.spread / 200 + s.slippage / 100);   // połowa spreadu i poślizg przy kupnie
  const effSell = sellAt * (1 - s.spread / 200 - s.slippage / 100); // i przy sprzedaży
  if (!(s.capital > 0) || !(effBuy > 0)) return null;
  const feeBuy = fee(s.capital, s.usedTurnover, s);
  const perShare = effBuy * fx * (1 + s.fxCost / 100);
  let shares = Math.max(0, s.capital - feeBuy) / perShare;
  if (!s.fractional) shares = Math.floor(shares);
  if (!(shares > 0)) return null;
  const cost = shares * perShare + feeBuy;
  const sellTurnover = shares * effSell * fx;
  const feeSell = fee(sellTurnover, s.usedTurnover + shares * effBuy * fx, s);
  const proceeds = sellTurnover * (1 - s.fxCost / 100) - feeSell;
  const result = proceeds - cost;
  return { shares, cost, proceeds, result, ret: (result / cost) * 100, fees: feeBuy + feeSell, unused: s.capital - cost,
    gross: (sellAt / s.buy - 1) * 100 };
}

/** Cena sprzedaży, przy której wynik po kosztach wynosi zero. */
export function breakEven(s: Sim) {
  if (!simulate(s, s.buy)) return null;
  let lo = s.buy * 0.5, hi = s.buy * 3;
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2;
    if ((simulate(s, mid)?.result ?? -1) < 0) lo = mid; else hi = mid;
  }
  return hi;
}
