// Model DCF dwufazowy (lata 1-5 i 6-10) z marżą FCF dochodzącą liniowo do docelowej.
export type Inputs = {
  revenue: number; marginNow: number; shares: number; cash: number; debt: number; price: number;
  r: number; tg: number;
};
export type Scenario = { name: string; g1: number; g2: number; marginT: number };

export function perShare(i: Inputs, s: Scenario): number {
  if (!i.revenue || !i.shares || i.r <= i.tg) return NaN;
  let rev = i.revenue, pv = 0, fcf = 0;
  for (let t = 1; t <= 10; t++) {
    rev *= 1 + (t <= 5 ? s.g1 : s.g2);
    const m = i.marginNow + (s.marginT - i.marginNow) * (t / 10);
    fcf = rev * m;
    pv += fcf / Math.pow(1 + i.r, t);
  }
  const tv = (fcf * (1 + i.tg)) / (i.r - i.tg) / Math.pow(1 + i.r, 10);
  return (pv + tv + i.cash - i.debt) / i.shares;
}

/** Stałe roczne tempo wzrostu przychodów (10 lat), przy którym wycena = cena rynkowa. */
export function impliedGrowth(i: Inputs, marginT: number): number | null {
  const f = (g: number) => perShare(i, { name: "", g1: g, g2: g, marginT }) - i.price;
  let lo = -0.5, hi = 3;
  if (!(f(hi) > 0) || !(f(lo) < 0)) return null;
  for (let k = 0; k < 100; k++) { const mid = (lo + hi) / 2; if (f(mid) < 0) lo = mid; else hi = mid; }
  return (lo + hi) / 2;
}
