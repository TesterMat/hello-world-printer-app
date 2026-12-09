"use client";
export function Num({ label, v, on, cls = "" }: { label: string; v: number; on: (x: number) => void; cls?: string }) {
  return (
    <label className="block text-xs text-neutral-400">{label}
      <input type="number" inputMode="decimal" step="any" value={Number.isFinite(v) && v !== 0 ? v : ""} placeholder="0"
        onChange={(e) => on(parseFloat(e.target.value) || 0)} className={`mt-1 text-neutral-100 ${cls}`} />
    </label>
  );
}
export function Pills<T extends string>({ items, value, on }: { items: readonly T[]; value: T; on: (x: T) => void }) {
  return (
    <div className="flex gap-2 overflow-x-auto">
      {items.map((t) => <button key={t} onClick={() => on(t)} className={`shrink-0 rounded-full px-3 py-1 text-sm ${value === t ? "bg-sky-600" : "bg-neutral-800"}`}>{t}</button>)}
    </div>
  );
}
