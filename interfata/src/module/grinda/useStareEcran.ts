/** Ce vede și ce a ales utilizatorul: vederea (toată grinda sau o deschidere), elementul ales, panoul deschis. */
import { useCallback, useMemo, useState } from 'react';
import type { CheieDesen } from '@/comune/desen';

export type Panou = 'context' | 'propunere' | 'redistribuiri';
export interface StareEcran {
  /** null = toată grinda. */
  deschidere: number | null;
  aleasa: CheieDesen | null;
  /** Alegerea vine din tastatură: editorul primește focusul. */
  cuFocus: boolean;
  panou: Panou;
}

export function useStareEcran(numarDeschideri: number) {
  const inceput = numarDeschideri === 1 ? 0 : null;
  const [stare, setStare] = useState<StareEcran>({ deschidere: inceput, aleasa: null, cuFocus: false, panou: 'context' });
  // grinda poate pierde deschideri la anulare sau la recitirea din ETABS
  const valida = stare.deschidere === null || stare.deschidere < numarDeschideri;
  const aleasa = stare.aleasa && stare.aleasa.deschidere < numarDeschideri ? stare.aleasa : null;

  const alege = useCallback((cheie: CheieDesen | null, cuFocus = false) =>
    setStare((s) => ({ ...s, aleasa: cheie, cuFocus, panou: cheie && s.panou !== 'propunere' ? 'context' : s.panou })), []);
  const arata = useCallback((deschidere: number | null) => setStare((s) => ({
    ...s, deschidere, cuFocus: false,
    aleasa: s.aleasa && (deschidere === null || s.aleasa.deschidere === deschidere) ? s.aleasa : null,
  })), []);
  const deschidePanoul = useCallback((panou: Panou) => setStare((s) => ({ ...s, panou, aleasa: panou === 'context' ? s.aleasa : null })), []);
  return useMemo(() => ({
    ...stare, deschidere: valida ? stare.deschidere : inceput, aleasa, alege, arata, deschidePanoul,
  }), [stare, valida, inceput, aleasa, alege, arata, deschidePanoul]);
}
export type Ecran = ReturnType<typeof useStareEcran>;
