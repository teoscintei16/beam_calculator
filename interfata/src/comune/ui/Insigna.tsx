import { Check, CircleDashed, TriangleAlert, X } from 'lucide-react';
import { clase } from '../clase';

export type Stare = 'necalculata' | 'ok' | 'atentie' | 'nu';
const FORME = {
  ok: { Semn: Check, clasa: 'ok', text: 'Verificată' },
  atentie: { Semn: TriangleAlert, clasa: 'warning', text: 'Cu atenționări' },
  nu: { Semn: X, clasa: 'nok', text: 'Nu trece' },
  necalculata: { Semn: CircleDashed, clasa: 'na', text: 'Necalculată' },
};

/** Starea unei grinzi sau deschideri: simbol, contur și umplere diferite, nu doar ton. */
export function Insigna({ stare, text, faraText }: { stare: Stare; text?: string; faraText?: boolean }) {
  const { Semn, clasa, text: implicit } = FORME[stare];
  return (
    <span className={clase('ui-badge', clasa, faraText && 'doar-semn')} title={faraText ? (text ?? implicit) : undefined}>
      <Semn size={11} strokeWidth={2.5} aria-hidden />
      {faraText ? <span className="visually-hidden">{text ?? implicit}</span> : (text ?? implicit)}
    </span>
  );
}
