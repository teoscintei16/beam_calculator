import { Minus, Plus } from 'lucide-react';

/** Număr întreg cu − și +; săgețile sus / jos merg din tastatură. */
export function Pas({ valoare, minim = 0, maxim = 30, schimba, eticheta, focus }: {
  valoare: number;
  minim?: number;
  maxim?: number;
  schimba: (v: number) => void;
  eticheta: string;
  focus?: boolean;
}) {
  const pune = (v: number) => schimba(Math.max(minim, Math.min(maxim, Math.round(v))));
  return (
    <span className="pas" role="group" aria-label={eticheta}>
      <button type="button" aria-label={`${eticheta}: scade`} disabled={valoare <= minim} onClick={() => pune(valoare - 1)}><Minus size={12} /></button>
      <input inputMode="numeric" aria-label={eticheta} value={valoare} data-focus={focus || undefined} onFocus={(e) => e.target.select()}
        onChange={(e) => pune(Number(e.target.value.replace(/\D/g, '')) || 0)}
        onKeyDown={(e) => {
          const d = { ArrowUp: 1, ArrowDown: -1 }[e.key];
          if (d) { e.preventDefault(); pune(valoare + d); }
        }} />
      <button type="button" aria-label={`${eticheta}: crește`} disabled={valoare >= maxim} onClick={() => pune(valoare + 1)}><Plus size={12} /></button>
    </span>
  );
}

export function Diametru({ valoare, variante, schimba, eticheta }: {
  valoare: number;
  variante: readonly number[];
  schimba: (v: number) => void;
  eticheta: string;
}) {
  const toate = variante.includes(valoare) ? variante : [...variante, valoare].sort((a, b) => a - b);
  return (
    <span className="diametru">
      <i aria-hidden>Ø</i>
      <select aria-label={eticheta} value={valoare} onChange={(e) => schimba(Number(e.target.value))}>
        {toate.map((d) => <option key={d} value={d}>{d}</option>)}
      </select>
    </span>
  );
}
