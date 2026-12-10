"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { plTime, useData } from "@/lib/data";

export function Card({ title, children, right }: { title?: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="rounded-2xl border border-neutral-800 bg-neutral-900 p-4">
      {title && (
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-neutral-100">{title}</h2>
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, sub, cls = "" }: { label: string; value: ReactNode; sub?: ReactNode; cls?: string }) {
  return (
    <div>
      <div className="text-xs text-neutral-400">{label}</div>
      <div className={`text-xl font-semibold tabular-nums ${cls}`}>{value}</div>
      {sub && <div className="text-xs tabular-nums">{sub}</div>}
    </div>
  );
}

export function Src({ children }: { children: ReactNode }) {
  return <span className="text-[11px] text-neutral-500">{children}</span>;
}

export function Badge({ children, kind = "neutral" }: { children: ReactNode; kind?: "ok" | "warn" | "bad" | "neutral" }) {
  const c = { ok: "bg-emerald-900/50 text-emerald-300", warn: "bg-amber-900/50 text-amber-300",
    bad: "bg-red-900/50 text-red-300", neutral: "bg-neutral-800 text-neutral-300" }[kind];
  return <span className={`rounded-full px-2 py-0.5 text-[11px] ${c}`}>{children}</span>;
}

export const NoData = ({ what = "" }: { what?: string }) => (
  <p className="text-sm text-neutral-400">Brak zweryfikowanych danych{what ? `: ${what}` : ""}.</p>
);

export function Details({ summary, children }: { summary: string; children: ReactNode }) {
  return (
    <details className="group mt-2">
      <summary className="cursor-pointer text-sm text-sky-400">{summary}</summary>
      <div className="mt-2 space-y-2 text-sm text-neutral-300">{children}</div>
    </details>
  );
}

const TABS = [
  ["/", "Dzisiaj", "☀️"], ["/radar/", "Radar", "📡"], ["/kalendarz/", "Kalendarz", "📅"], ["/spolki/", "Spółki", "🏢"], ["/swiat/", "Świat", "🌍"], ["/wykres/", "Spółka", "📈"],
  ["/wycena/", "Wycena", "⚖️"], ["/decyzja/", "Decyzja", "🛡️"], ["/portfel/", "Portfel", "💼"],
  ["/kalkulator/", "Kalkulator", "🧮"], ["/alerty/", "Alerty", "⚡"],
] as const;

export function Nav() {
  const path = usePathname();
  return (
    <nav className="fixed inset-x-0 bottom-0 z-20 border-t border-neutral-800 bg-neutral-950/95 backdrop-blur md:static md:border-0 md:bg-transparent">
      <ul className="mx-auto flex max-w-4xl overflow-x-auto pb-[env(safe-area-inset-bottom)] md:flex-wrap md:gap-2">
        {TABS.map(([href, label, icon]) => {
          const active = href === "/" ? path === "/" : path?.startsWith(href.slice(0, -1));
          return (
            <li key={href} className="min-w-[3.7rem] flex-1 md:min-w-0 md:flex-none">
              <Link href={href} ref={active ? (el) => { el?.scrollIntoView({ block: "nearest", inline: "center" }); } : undefined}
                className={`flex flex-col items-center px-0 py-2 text-[10px] md:flex-row md:gap-1 md:rounded-full md:px-3 md:text-sm ${active ? "text-sky-400 md:bg-neutral-800" : "text-neutral-400"}`}>
                <span className="text-lg md:text-sm" aria-hidden>{icon}</span>{label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function Freshness() {
  const { data, error } = useData();
  if (error) return <Badge kind="bad">Brak danych ({error})</Badge>;
  if (!data?.meta) return <Badge>Ładowanie…</Badge>;
  const age = (Date.now() - new Date(data.meta.generated_at).getTime()) / 60000;
  return <Badge kind={age > 60 ? "warn" : "ok"}>Dane z {plTime(data.meta.generated_at)}{age > 60 ? " – nieaktualne" : ""}</Badge>;
}

export function Page({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="mx-auto w-full max-w-3xl space-y-3 px-3 pb-28 pt-3 md:pb-10">
      <header className="flex items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{title}</h1>
        <Freshness />
      </header>
      {children}
    </main>
  );
}
