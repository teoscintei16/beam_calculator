/** Mărimea schiței pe ecran, în trepte, ca desenul să se refacă numai la o redimensionare vizibilă. */
import { type RefObject, useLayoutEffect, useState } from 'react';
import type { LocEcran } from '@/api/tipuri';

const TREAPTA = 60; // px
const SUBSOL = 40; // px, bara de sub desen
export const MARGINE = 20; // px în jurul desenului încadrat

/** undefined = încă nemăsurat; null = fără mărime (nu se vede). */
export function useLocEcran(nod: RefObject<HTMLElement | null>): LocEcran | null | undefined {
  const [loc, setLoc] = useState<string | null>();
  useLayoutEffect(() => {
    if (!nod.current) return;
    const { current } = nod;
    const masoara = () => {
      const { width, height } = current.getBoundingClientRect();
      const px = (v: number) => Math.max(Math.floor((v - 2 * MARGINE) / TREAPTA) * TREAPTA, TREAPTA);
      setLoc(width && height ? `${px(width)} ${px(height - SUBSOL)}` : null);
    };
    masoara();
    const marime = new ResizeObserver(masoara);
    marime.observe(current);
    return () => marime.disconnect();
  }, [nod]);
  if (!loc) return loc as null | undefined;
  const [latime, inaltime] = loc.split(' ').map(Number);
  return { latime, inaltime };
}
