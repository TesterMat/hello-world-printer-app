"use client";
import { useEffect, useState } from "react";
import { Card, Src } from "@/components/ui";
import { plTime, type Briefing, type Data } from "@/lib/data";

export const QUESTIONS: [string, string, string][] = [
  ["swiat", "🌐", "Co wydarzyło się na świecie?"], ["panstwa", "🏛️", "Jakie decyzje podjęły państwa?"],
  ["kapital", "💵", "Dokąd przepływa kapitał?"], ["technologia", "🔧", "Co zmieniło się w technologii?"],
  ["kontrakty", "📝", "Jakie podpisano kontrakty?"], ["ipo", "📅", "Jakie zbliżają się IPO?"],
  ["moje_spolki", "📈", "Dlaczego moje spółki rosną lub spadają?"], ["wartosc", "🧮", "Czy zmieniła się ich wartość?"],
  ["bledy", "🛡️", "Jakich błędów powinienem uniknąć?"],
];
const VOICE: [keyof NonNullable<NonNullable<Briefing["content"]>["glos"]>, string][] = [["s15", "15 sekund"], ["s60", "60 sekund"], ["s180", "3 minuty"]];

/** Czyta tekst głosem przeglądarki (synteza mowy urządzenia, bez wysyłania danych). */
export function useSpeech() {
  const [playing, setPlaying] = useState<string | null>(null);
  const [supported, setSupported] = useState(false);
  useEffect(() => { setSupported("speechSynthesis" in window); return () => { if ("speechSynthesis" in window) window.speechSynthesis.cancel(); }; }, []);
  const stop = () => { window.speechSynthesis.cancel(); setPlaying(null); };
  const play = (id: string, text: string) => {
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "pl-PL";
    const pl = window.speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith("pl"));
    if (pl) u.voice = pl;
    u.onend = u.onerror = () => setPlaying(null);
    setPlaying(id);
    window.speechSynthesis.speak(u);
  };
  return { playing, supported, play, stop };
}

export function MorningCard({ data }: { data: Data | null }) {
  const sp = useSpeech();
  const b = data?.briefings?.find((x) => x.content?.dziewiec_pytan);
  const c = b?.content;
  if (!b || !c?.dziewiec_pytan) return null;
  return (
    <Card title="Morning Intelligence" right={<Src>{b.title}, {plTime(b.time)}</Src>}>
      <ul className="space-y-3">
        {QUESTIONS.map(([k, icon, q]) => {
          const a = c.dziewiec_pytan?.[k] || "Brak zweryfikowanych danych";
          return (
            <li key={k}>
              <div className="text-sm font-semibold"><span className="mr-2">{icon}</span>{q}</div>
              <p className={`mt-0.5 pl-7 text-sm leading-relaxed ${a.startsWith("Brak zweryfikowanych") ? "text-neutral-500" : "text-neutral-200"}`}>{a}</p>
            </li>
          );
        })}
      </ul>
      {c.jutro && <p className="mt-4 border-t border-neutral-800 pt-3 text-sm"><b>Najbliższa sesja:</b> {c.jutro}</p>}
      {c.glos && sp.supported && (
        <div className="mt-4 border-t border-neutral-800 pt-3">
          <div className="mb-2 text-xs text-neutral-400">Raport głosowy</div>
          <div className="grid grid-cols-3 gap-2">
            {VOICE.map(([k, label]) => (
              <button key={k} onClick={() => (sp.playing === k ? sp.stop() : sp.play(k, c.glos![k]))}
                className={`rounded-lg border px-2 py-3 text-sm ${sp.playing === k ? "border-sky-500 bg-sky-950" : "border-neutral-700"}`}>
                {sp.playing === k ? "⏹ zatrzymaj" : `🎧 ${label}`}
              </button>
            ))}
          </div>
          <Src>Czyta syntezator mowy Twojego urządzenia (głos zależy od telefonu lub przeglądarki). To zwykły lektor – nie naśladuje niczyjego głosu.</Src>
        </div>
      )}
    </Card>
  );
}
