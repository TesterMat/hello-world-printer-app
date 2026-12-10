"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Stat } from "@/components/ui";
import { num, type Data } from "@/lib/data";
import { EMPTY_PORTFOLIO, portfolioValue, type Portfolio } from "@/lib/tools";

/** Górny pasek pulpitu: kapitał, gotówka, ekspozycja (z Portfela w tej przeglądarce) i stan monitoringu. */
export function CapitalRow({ data }: { data: Data | null }) {
  const [p, setP] = useState<Portfolio>(EMPTY_PORTFOLIO);
  useEffect(() => { try { setP({ ...EMPTY_PORTFOLIO, ...(JSON.parse(localStorage.getItem("portfel") || "null") || {}) }); } catch {} }, []);
  const fx = data?.quotes?.["USDPLN=X"]?.price ?? 0;
  const v = fx ? portfolioValue(p, (t) => data?.quotes?.[t]?.price ?? data?.world?.rows.find((r) => r.ticker === t)?.price ?? null, fx) : null;
  const total = v?.total ?? 0, cash = v ? p.cashPln + p.cashUsd * fx : 0;
  const empty = !total;
  const age = data?.meta ? Math.max(0, (Date.now() - Date.parse(data.meta.generated_at)) / 60000) : null;
  return (
    <section className="grid grid-cols-2 gap-3 rounded-2xl border border-neutral-800 bg-neutral-900 p-4 md:grid-cols-4">
      <Stat label="Kapitał" value={empty ? "—" : `${num(total, 0)} zł`} sub={!empty ? undefined : !fx && (p.cashPln || p.positions.length) ? <span className="text-amber-400">brak kursu USD/PLN</span> : <Link className="text-sky-400" href="/portfel/">uzupełnij portfel →</Link>} />
      <Stat label="Gotówka" value={empty ? "—" : `${num(cash, 0)} zł`} />
      <Stat label="Ekspozycja na akcje" value={empty ? "—" : `${num((1 - cash / total) * 100, 1)}%`} />
      <Stat label="Monitoring" value={age == null ? "brak danych" : age <= 30 ? "działa" : "przerwa"} cls={age != null && age <= 30 ? "text-emerald-400" : "text-amber-400"}
        sub={age == null ? undefined : <span className="text-neutral-500">ostatni cykl {Math.round(age)} min temu</span>} />
    </section>
  );
}
