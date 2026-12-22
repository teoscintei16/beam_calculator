/** Ce vede și ce a ales utilizatorul: armarea sau eforturile, toată grinda sau o deschidere, elementul ales, panoul. */
import { useCallback, useMemo, useState } from 'react';
import type { CheieDesen } from '@/comune/desen';

export type Panou = 'context' | 'propunere' | 'redistribuiri';
export type Strat = 'armare' | 'eforturi';
export interface StareEcran {
  /** Pe schiță: armarea sau diagramele de eforturi. */
  strat: Strat;
  /** null = toată grinda. */
  deschidere: number | null;
  aleasa: CheieDesen | null;
  /** Alegerea vine din tastatură: editorul primește focusul. */
  cuFocus: boolean;
  panou: Panou;
}

/** Se ține minte cât e programul deschis: rămâne la trecerea între grinzi. */
let ultimulStrat: Strat = 'armare';

export function useStareEcran(numarDeschideri: number, cuDiagrame: boolean) {
  const inceput = numarDeschideri === 1 ? 0 : null;
  const [stare, setStare] = useState<StareEcran>({ strat: ultimulStrat, deschidere: inceput, aleasa: null, cuFocus: false, panou: 'context' });
  // grinda poate pierde deschideri la anulare sau la recitirea din ETABS
  const valida = stare.deschidere === null || stare.deschidere < numarDeschideri;
  const aleasa = stare.aleasa && stare.aleasa.deschidere < numarDeschideri ? stare.aleasa : null;

  const alege = useCallback((cheie: CheieDesen | null, cuFocus = false) =>
    setStare((s) => ({ ...s, aleasa: cheie, cuFocus, panou: cheie && s.panou !== 'propunere' ? 'context' : s.panou })), []);
  const arata = useCallback((deschidere: number | null) => setStare((s) => ({
    ...s, deschidere, cuFocus: false,
    aleasa: s.aleasa && (deschidere === null || s.aleasa.deschidere === deschidere) ? s.aleasa : null,
  })), []);
  const arataStratul = useCallback((strat: Strat) => setStare((s) => ({ ...s, strat: (ultimulStrat = strat) })), []);
  const deschidePanoul = useCallback((panou: Panou) => setStare((s) => ({ ...s, panou, aleasa: panou === 'context' ? s.aleasa : null })), []);
  return useMemo(() => ({
    ...stare, strat: cuDiagrame ? stare.strat : 'armare' as const, deschidere: valida ? stare.deschidere : inceput, aleasa, alege, arata, arataStratul, deschidePanoul,
  }), [stare, cuDiagrame, valida, inceput, aleasa, alege, arata, arataStratul, deschidePanoul]);
}
export type Ecran = ReturnType<typeof useStareEcran>;

/** Desenul cerut pentru ce se vede: același pe ecran și la export. */
export const vedereaDe = ({ strat, deschidere }: Pick<Ecran, 'strat' | 'deschidere'>) =>
  strat === 'eforturi' ? strat : deschidere === null ? 'ansamblu' as const : 'deschidere' as const;
