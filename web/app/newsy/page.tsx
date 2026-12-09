"use client";
import { useState } from "react";
import { Badge, Card, NoData, Page } from "@/components/ui";
import { plTime, useData } from "@/lib/data";

export default function NewsPage() {
  const { data } = useData();
  const sections = Array.from(new Set((data?.news || []).map((n) => n.section)));
  const [sec, setSec] = useState<string>("Wszystkie");
  const items = (data?.news || []).filter((n) => sec === "Wszystkie" || n.section === sec)
    .sort((a, b) => b.published.localeCompare(a.published));
  return (
    <Page title="Newsy i radar wypowiedzi">
      <div className="flex gap-2 overflow-x-auto">
        {["Wszystkie", ...sections].map((s) => (
          <button key={s} onClick={() => setSec(s)}
            className={`shrink-0 rounded-full px-3 py-1 text-sm ${sec === s ? "bg-sky-600" : "bg-neutral-800"}`}>{s}</button>
        ))}
      </div>
      <Card>
        {items.length ? (
          <ul className="divide-y divide-neutral-800">
            {items.map((n) => (
              <li key={n.key + n.section} className="py-2">
                <a href={n.link} target="_blank" rel="noreferrer" className="text-sm hover:underline">{n.title}</a>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-neutral-500">
                  <span>{n.source}</span><span>{plTime(n.published)}</span><span>{n.section}</span>
                  <Badge kind={n.verification.startsWith("oficjalne") ? "ok" : "warn"}>{n.verification}</Badge>
                </div>
              </li>
            ))}
          </ul>
        ) : <NoData what="wiadomości" />}
      </Card>
      <p className="text-xs text-neutral-500">Nagłówki z agregatorów (Google News, MarketWatch, CNBC) są niezweryfikowane – przed decyzją sprawdź źródło oficjalne. Ocenę istotności robi skaner co 15 minut (zakładka Alerty).</p>
    </Page>
  );
}
