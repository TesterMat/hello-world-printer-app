"use client";
import { useState } from "react";
import { Badge, Card, NoData, Page } from "@/components/ui";
import { Pills } from "@/components/fields";
import { plTime, useData, type Signal } from "@/lib/data";
import { Delivery } from "@/components/notifications";

const DIR: Record<string, string> = { wzrost: "text-emerald-400", spadek: "text-red-400" };

function SignalView({ s }: { s: Signal }) {
  return (
    <div className="space-y-2 text-sm">
      <div className="flex flex-wrap gap-2">
        <Badge kind={s.wartosc_czy_nastroje === "wartość firmy" ? "ok" : "warn"}>{s.wartosc_czy_nastroje}</Badge>
        {s.kategoria && <Badge kind="neutral">{s.kategoria}</Badge>}
        <Badge>pewność {s.pewnosc}%</Badge>
        {s.niepewnosc && <Badge kind={s.niepewnosc === "wysoka" ? "bad" : s.niepewnosc === "średnia" ? "warn" : "ok"}>niepewność: {s.niepewnosc}</Badge>}
        <span className={DIR[s.kierunek_ceny] || "text-amber-300"}>możliwy kierunek ceny: {s.kierunek_ceny}</span>
      </div>
      <p><b>Co się wydarzyło?</b> {s.co_sie_wydarzylo}</p>
      <p><b>Dlaczego to ważne?</b> {s.dlaczego_wazne}</p>
      {s.spolki.map((x, i) => <p key={i} className={DIR[x.kierunek]}>{x.ticker}: {x.dlaczego}</p>)}
      <p className="text-neutral-400"><b>Argumenty przeciwne:</b> {s.argumenty_przeciwne}</p>
      <p className="text-amber-300"><b>Do potwierdzenia:</b> {s.do_potwierdzenia}</p>
      {s.zrodla.length > 0 && <ul className="list-disc pl-5 text-xs text-neutral-500">{s.zrodla.map((z, i) => <li key={i}>{z}</li>)}</ul>}
    </div>
  );
}

export default function Alerts() {
  const { data } = useData();
  const [cat, setCat] = useState("Wszystkie");
  const cats = ["Wszystkie", ...Array.from(new Set((data?.alerts || []).map((a) => a.signal?.kategoria || (a.signal ? "bez kategorii" : "cena i plan kupna"))))];
  const shown = (data?.alerts || []).filter((a) => cat === "Wszystkie" || (a.signal?.kategoria || (a.signal ? "bez kategorii" : "cena i plan kupna")) === cat);
  return (
    <Page title="Alerty">
      <Delivery data={data} />
      {cats.length > 2 && <Pills items={cats} value={cat} on={setCat} />}
      {data?.last_signal && !data.last_signal.istotny && (
        <Card title="Ostatnia ocena skanera (bez alertu)"><SignalView s={data.last_signal} /></Card>
      )}
      {shown.length ? shown.map((a, i) => (
        <Card key={i} title={`Alert ${plTime(a.time)}${a.priority ? ` · ${a.priority}` : ""}`}>
          {a.signal ? <SignalView s={a.signal} /> : <pre className="whitespace-pre-wrap font-sans text-sm">{a.text}</pre>}
        </Card>
      )) : <Card><NoData what="alerty – skaner nie znalazł nic istotnego" /></Card>}
      <p className="text-xs text-neutral-500">Skaner co 15 minut (7:00–24:00 czasu PL, dni robocze) sprawdza nowe newsy, wypowiedzi i ruchy cen. Alert wysyła na Telegram/e-mail tylko przy istotnych zdarzeniach, przekroczeniu Twoich progów cenowych lub gwałtownym ruchu (np. S&P 500 ±0,5%, USD/PLN ±0,7% w 15 min). Alert wyjaśnia – nie nakazuje kupna ani sprzedaży.</p>
    </Page>
  );
}
