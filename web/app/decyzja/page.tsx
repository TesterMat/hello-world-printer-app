"use client";
import { useState } from "react";
import { Badge, Card, Details, Page, Src } from "@/components/ui";
import { Num } from "@/components/fields";
import { Dossier } from "@/components/dossier";
import { num, plTime, useData, useStored } from "@/lib/data";

const CHECKS = [
  "Rozumiem model biznesowy – umiem wyjaśnić, na czym firma zarabia.",
  "Zweryfikowałem instrument (ticker, giełda) i źródła informacji.",
  "Dane finansowe są aktualne (ostatni raport kwartalny).",
  "Znam przedział wartości z mojej wyceny.",
  "Sprawdziłem margines bezpieczeństwa przy obecnej cenie.",
  "Uwzględniłem politykę monetarną i stopy procentowe.",
  "Sprawdziłem lock-upy, emisje i zmiany indeksowe.",
  "Znam argumenty przeciwne mojej tezie.",
  "Uwzględniłem prowizje, spread i kurs walutowy.",
  "Nie działam pod wpływem FOMO ani paniki.",
  "Wielkość pozycji mieści się w moich limitach.",
  "Znam warunki, które unieważniają moją tezę.",
];
type Entry = {
  id: string; time: string; ticker: string; decision: string; thesis: string; price: number; value: number;
  against: string; invalidation: string; exitPlan: string; emotion: string; checks: boolean[]; outcome?: string;
};
const DECISIONS = ["Nie robię nic (czekam)", "Rozważam zakup", "Rozważam sprzedaż", "Odrzucam tezę"];
const EMOTIONS = ["spokój", "ekscytacja / FOMO", "strach", "niepewność", "presja czasu"];
const BLANK = { ticker: "", decision: DECISIONS[0], thesis: "", price: 0, value: 0, against: "", invalidation: "", exitPlan: "", emotion: EMOTIONS[0] };

export default function DecisionPage() {
  const [checks, setChecks] = useStored<boolean[]>("decyzja-checks", CHECKS.map(() => false));
  const [draft, setDraft] = useStored<typeof BLANK>("decyzja-draft", BLANK);
  const [journal, setJournal] = useStored<Entry[]>("dziennik", []);
  const [msg, setMsg] = useState("");
  const { data } = useData();
  const done = checks.filter(Boolean).length;
  const missing = CHECKS.filter((_, i) => !checks[i]);
  const trade = draft.decision.startsWith("Rozważam");
  const hot = draft.emotion !== "spokój";
  const prem = draft.price > 0 && draft.value > 0 ? (draft.price / draft.value - 1) * 100 : null;
  const txt = (k: keyof typeof BLANK, label: string, ph = "") => (
    <label className="block text-xs text-neutral-400">{label}
      <textarea rows={2} value={draft[k] as string} placeholder={ph} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })}
        className="mt-1 w-full rounded-lg border border-neutral-700 bg-neutral-950 p-2 text-sm text-neutral-100" />
    </label>
  );
  const save = () => {
    if (!draft.ticker || !draft.thesis) { setMsg("Wpisz spółkę i tezę."); return; }
    setJournal([{ ...draft, id: String(Date.now()), time: new Date().toISOString(), checks }, ...journal]);
    setDraft(BLANK); setChecks(CHECKS.map(() => false)); setMsg("Zapisano w dzienniku.");
  };
  return (
    <Page title="Decyzja">
      <Dossier data={data} />
      <Card title="Filtr nieracjonalnych decyzji" right={<Badge kind={done === CHECKS.length ? "ok" : "warn"}>{done}/{CHECKS.length}</Badge>}>
        <p className="mb-2 text-xs text-neutral-400">Nie chodzi o to, ile mądrych decyzji podejmiesz, tylko ilu głupich unikniesz.</p>
        <ul className="divide-y divide-neutral-800">
          {CHECKS.map((c, i) => (
            <li key={i}><label className="flex items-start gap-3 py-2 text-sm">
              <input type="checkbox" className="mt-1 w-auto" checked={!!checks[i]} onChange={(e) => setChecks(CHECKS.map((_, j) => (j === i ? e.target.checked : !!checks[j])))} />{c}
            </label></li>
          ))}
        </ul>
        <div className="mt-3 h-2 rounded-full bg-neutral-800"><div className="h-2 rounded-full bg-sky-500" style={{ width: `${(done / CHECKS.length) * 100}%` }} /></div>
        <p className="mt-2 text-sm">{done === CHECKS.length
          ? "Wszystkie kryteria sprawdzone. To nie gwarantuje zysku ani słuszności decyzji."
          : "Potrzebna dodatkowa analiza. Brak transakcji jest pełnoprawną decyzją."}</p>
        <button className="mt-1 text-xs text-sky-400" onClick={() => setChecks(CHECKS.map(() => false))}>Wyczyść</button>
      </Card>

      <Card title="Zapisz decyzję w dzienniku">
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-xs text-neutral-400">Spółka (ticker)
            <input value={draft.ticker} onChange={(e) => setDraft({ ...draft, ticker: e.target.value.toUpperCase().trim() })} className="mt-1 text-neutral-100" />
          </label>
          <label className="block text-xs text-neutral-400">Decyzja
            <select value={draft.decision} onChange={(e) => setDraft({ ...draft, decision: e.target.value })} className="mt-1">{DECISIONS.map((d) => <option key={d}>{d}</option>)}</select>
          </label>
          <Num label="Cena rynkowa (USD)" v={draft.price} on={(x) => setDraft({ ...draft, price: x })} />
          <Num label="Moja wartość bazowa (USD)" v={draft.value} on={(x) => setDraft({ ...draft, value: x })} />
        </div>
        {prem != null && <p className="mt-2 text-sm">Cena jest <b className={prem > 0 ? "text-red-400" : "text-emerald-400"}>{num(Math.abs(prem), 0)}% {prem > 0 ? "powyżej" : "poniżej"}</b> Twojej wartości.</p>}
        <div className="mt-3 space-y-3">
          {txt("thesis", "Teza: dlaczego? Co wiem, czego nie wie rynek?")}
          {txt("against", "Najmocniejsze argumenty przeciwne")}
          {txt("invalidation", "Co musiałoby się stać, żebym uznał, że się mylę?")}
          {txt("exitPlan", "Plan wyjścia / horyzont")}
          <label className="block text-xs text-neutral-400">Co teraz czuję?
            <select value={draft.emotion} onChange={(e) => setDraft({ ...draft, emotion: e.target.value })} className="mt-1">{EMOTIONS.map((d) => <option key={d}>{d}</option>)}</select>
          </label>
        </div>
        {trade && (missing.length > 0 || hot || (prem != null && prem > 0 && draft.decision === "Rozważam zakup")) && (
          <div className="mt-3 rounded-lg border border-amber-700 bg-amber-950/40 p-3 text-sm">
            <b className="text-amber-300">Zatrzymaj się na chwilę:</b>
            <ul className="mt-1 list-disc pl-5">
              {missing.length > 0 && <li>{missing.length} z {CHECKS.length} kryteriów niesprawdzonych (np. „{missing[0]}”).</li>}
              {hot && <li>Zaznaczyłeś emocję „{draft.emotion}”. Rozważ odczekanie 24 h przed transakcją.</li>}
              {prem != null && prem > 0 && draft.decision === "Rozważam zakup" && <li>Kupujesz {num(prem, 0)}% powyżej własnej wyceny – nie masz marginesu bezpieczeństwa.</li>}
              {!draft.invalidation && <li>Nie określiłeś warunków unieważnienia tezy.</li>}
            </ul>
            <p className="mt-1 text-xs text-neutral-400">To ostrzeżenie, nie zakaz. Decyzja należy do Ciebie.</p>
          </div>
        )}
        <div className="mt-3 flex items-center gap-3">
          <button onClick={save} className="rounded-lg bg-sky-700 px-4 py-2 text-sm font-semibold">Zapisz w dzienniku</button>
          <span className="text-xs text-neutral-400">{msg}</span>
        </div>
      </Card>

      <Card title={`Dziennik decyzji (${journal.length})`}>
        {journal.length ? journal.map((e) => (
          <div key={e.id} className="mb-3 border-b border-neutral-800 pb-3 text-sm last:border-0">
            <div className="flex flex-wrap items-center gap-2"><b>{e.ticker}</b><Badge>{e.decision}</Badge><Badge kind={e.checks.every(Boolean) ? "ok" : "warn"}>{e.checks.filter(Boolean).length}/{CHECKS.length}</Badge>
              {e.emotion !== "spokój" && <Badge kind="warn">{e.emotion}</Badge>}<span className="ml-auto text-xs text-neutral-500">{plTime(e.time)}</span></div>
            <p className="mt-1">{e.thesis}</p>
            {e.price > 0 && <p className="text-xs text-neutral-400">Cena {num(e.price)} USD{e.value > 0 && ` · wartość ${num(e.value)} USD`}</p>}
            <Details summary="Szczegóły i wynik">
              {e.against && <p><b>Argumenty przeciwne:</b> {e.against}</p>}
              {e.invalidation && <p><b>Unieważnienie tezy:</b> {e.invalidation}</p>}
              {e.exitPlan && <p><b>Plan wyjścia:</b> {e.exitPlan}</p>}
              <label className="block text-xs text-neutral-400">Co się potem wydarzyło? Czy proces był dobry – niezależnie od wyniku?
                <textarea rows={2} defaultValue={e.outcome || ""} onBlur={(ev) => setJournal(journal.map((x) => (x.id === e.id ? { ...x, outcome: ev.target.value } : x)))}
                  className="mt-1 w-full rounded-lg border border-neutral-700 bg-neutral-950 p-2 text-sm text-neutral-100" />
              </label>
              <button className="text-xs text-red-400" onClick={() => setJournal(journal.filter((x) => x.id !== e.id))}>Usuń wpis</button>
            </Details>
          </div>
        )) : <p className="text-sm text-neutral-400">Pusto. Zapisuj także decyzje „nie robię nic” – one też są decyzjami.</p>}
        <Src>Dziennik jest zapisany tylko na tym urządzeniu. Wyczyszczenie danych przeglądarki go usunie.</Src>
      </Card>
    </Page>
  );
}
