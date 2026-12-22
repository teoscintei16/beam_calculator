/**
 * Toate animațiile interfeței. Un ecran cere un preset de aici, nu scrie durate proprii, ca setarea „Animații”
 * și `prefers-reduced-motion` să fie respectate peste tot.
 */
import { useSyncExternalStore } from 'react';
import type { Transition, Variants } from 'motion/react';

export type NivelAnimatii = 'complete' | 'reduse' | 'fara';

export const CURBA = [0.2, 0.8, 0.2, 1] as const;
export const ARC: Transition = { type: 'spring', stiffness: 420, damping: 36, mass: 0.9 };
export const ARC_MOALE: Transition = { type: 'spring', stiffness: 210, damping: 28 };

const preferinta = () => window.matchMedia('(prefers-reduced-motion: reduce)');
let nivel: NivelAnimatii = 'complete';
const ascultatori = new Set<() => void>();

/** Nivelul efectiv: setarea utilizatorului, cel mult „reduse” dacă Windows cere mai puțină mișcare. */
export function nivelAnimatii(): NivelAnimatii {
  return nivel === 'complete' && preferinta().matches ? 'reduse' : nivel;
}
export function seteazaNivelul(nou: NivelAnimatii) {
  nivel = nou;
  document.documentElement.dataset.animatii = nivelAnimatii();
  ascultatori.forEach((f) => f());
}
export const useNivelAnimatii = () =>
  useSyncExternalStore((f) => {
    ascultatori.add(f);
    return () => ascultatori.delete(f);
  }, nivelAnimatii);

/** Durata în secunde după nivel: complete / reduse (cel mult 0,12 s) / 0. */
export const durata = (secunde: number, n: NivelAnimatii = nivelAnimatii()) =>
  n === 'fara' ? 0 : n === 'reduse' ? Math.min(secunde, 0.12) : secunde;

export const tranzitie = (secunde = 0.26, intarziere = 0): Transition => ({
  duration: durata(secunde),
  delay: nivelAnimatii() === 'complete' ? intarziere : 0,
  ease: CURBA as unknown as [number, number, number, number],
});

/** Schimbarea ecranului: conținutul nou urcă ușor, cel vechi se stinge. */
export const ecran: Variants = {
  intra: { opacity: 0, y: 10, scale: 0.995 },
  aici: () => ({ opacity: 1, y: 0, scale: 1, transition: tranzitie(0.32) }),
  iese: () => ({ opacity: 0, y: -6, transition: tranzitie(0.14) }),
};
/** Liste: elementele apar pe rând. Întârzierea are un plafon, ca listele lungi să nu aștepte. */
export const element: Variants = {
  intra: { opacity: 0, y: 8 },
  aici: (i: number = 0) => ({ opacity: 1, y: 0, transition: tranzitie(0.3, Math.min(i, 14) * 0.028) }),
  iese: () => ({ opacity: 0, transition: tranzitie(0.12) }),
};
/** Panouri laterale și ferestre mici. */
export const panou: Variants = {
  intra: { opacity: 0, x: 18 },
  aici: () => ({ opacity: 1, x: 0, transition: tranzitie(0.28) }),
  iese: () => ({ opacity: 0, x: 12, transition: tranzitie(0.14) }),
};
/** Desenarea unei linii (`pathLength`): `custom` = întârzierea în secunde. */
export const linie: Variants = {
  intra: { pathLength: 0, opacity: 0 },
  aici: (intarziere: number = 0) => ({
    pathLength: 1, opacity: 1,
    transition: { pathLength: tranzitie(0.7, intarziere), opacity: tranzitie(0.08, intarziere) },
  }),
};
