/** Desenul de pe schiță: grinda din proiect sau, în timpul propunerii, varianta previzualizată. */
import { type Strat, vedereaDe } from '../useStareEcran';
import type { LocEcran } from '@/api/tipuri';
import { useOperatie } from '@/api/folosire';

export interface Previzualizare {
  varianta: number;
}

export function useDesen(id: string, strat: Strat, deschidere: number | null, cuSectiuni: boolean, previzualizare: Previzualizare | null, loc: LocEcran | null | undefined) {
  const cere = { id, vedere: vedereaDe({ strat, deschidere }), deschidere, cu_sectiuni: cuSectiuni, loc: loc ?? null };
  const actual = useOperatie('grinda.desen', cere, { activ: loc !== undefined });
  const propus = useOperatie('propunere.desen', { ...cere, varianta: previzualizare?.varianta ?? 0 }, { activ: previzualizare !== null && loc !== undefined });
  // cât se încarcă varianta rămâne desenul de acum, nu un gol
  const desen = previzualizare !== null && propus.data ? propus.data : actual.data;
  return { desen, eroare: actual.error ?? (previzualizare ? propus.error : null) };
}
