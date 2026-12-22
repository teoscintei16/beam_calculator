/**
 * Săgeata trasă cu mouse-ul de la un reazem: spre câmpul aceleiași deschideri (δ) sau spre alt reazem al grinzii.
 * Ascultă direct pe nod, înaintea deplasării schiței (`useVedere`), pe care o oprește cât ține tragerea.
 */
import { type RefObject, useEffect, useRef, useState } from 'react';
import type { FataGrinda, ZonaDesen } from '@/api/tipuri';
import type { Punct } from '@/comune/desen';
import type { Fata } from '../date';

export interface FataReazem {
  deschidere: number;
  sectiune: Fata;
}
export interface Tragere {
  dela: FataReazem;
  start: Punct;
  punct: Punct;
  tinta: FataGrinda | null;
}
const INALTIME_TINTA = 900; // mm peste și sub grindă în care ținta se prinde

/** Zona de sub punct, cu toleranță pe verticală. */
export function zonaLa([x, y]: Punct, zone: readonly ZonaDesen[], tolerantaY = INALTIME_TINTA): ZonaDesen | null {
  return zone.find((z) => x >= z.x && x <= z.x + z.latime && y >= z.y - tolerantaY && y <= z.y + z.inaltime + tolerantaY) ?? null;
}
export const centrul = (z: ZonaDesen): Punct => [z.x + z.latime / 2, z.y + z.inaltime / 2];

export function useTragere(continut: RefObject<SVGGElement | null>, zone: readonly ZonaDesen[],
  admisa: (dela: FataReazem, spre: FataGrinda) => boolean, gata: (dela: FataReazem, spre: FataGrinda) => void) {
  const [tragere, setTragere] = useState<Tragere | null>(null);
  const curente = useRef({ zone, admisa, gata });
  useEffect(() => {
    curente.current = { zone, admisa, gata };
  });
  useEffect(() => {
    const nod = continut.current;
    if (!nod) return;
    let activa: Tragere | null = null;
    const scrie = (t: Tragere | null) => {
      activa = t;
      setTragere(t);
    };
    const inDesen = (e: PointerEvent): Punct => {
      const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(nod.getScreenCTM()!.inverse());
      return [p.x, p.y];
    };
    const apasa = (e: PointerEvent) => {
      const maner = (e.target as Element).closest<SVGElement>('[data-maner]');
      if (!maner || e.button !== 0) return;
      e.stopPropagation();
      e.preventDefault();
      const [i, k] = maner.dataset.maner!.split('-');
      const z = curente.current.zone.find((x) => x.deschidere === Number(i) && x.sectiune === k);
      if (z) scrie({ dela: { deschidere: z.deschidere, sectiune: k as Fata }, start: centrul(z), punct: inDesen(e), tinta: null });
    };
    const misca = (e: PointerEvent) => {
      if (!activa) return;
      const punct = inDesen(e), z = zonaLa(punct, curente.current.zone);
      const tinta = z && curente.current.admisa(activa.dela, z) ? { deschidere: z.deschidere, sectiune: z.sectiune } : null;
      scrie({ ...activa, punct, tinta });
    };
    const lasa = () => {
      const t = activa;
      if (!t) return;
      scrie(null);
      if (t.tinta) curente.current.gata(t.dela, t.tinta);
    };
    const renunta = (e: KeyboardEvent) => {
      if (e.key !== 'Escape' || !activa) return;
      e.stopPropagation();
      scrie(null);
    };
    nod.addEventListener('pointerdown', apasa);
    window.addEventListener('pointermove', misca);
    window.addEventListener('pointerup', lasa);
    window.addEventListener('keydown', renunta, true);
    return () => {
      nod.removeEventListener('pointerdown', apasa);
      window.removeEventListener('pointermove', misca);
      window.removeEventListener('pointerup', lasa);
      window.removeEventListener('keydown', renunta, true);
    };
  }, [continut]);
  return tragere;
}
