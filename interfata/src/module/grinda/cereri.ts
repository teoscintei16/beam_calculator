/** Comenzile din paletă și de la tastatură ajung la ecran prin nume; dacă ecranul nu e deschis, nu se întâmplă nimic. */
import { useEffect, useRef } from 'react';

export type Cerere = 'propune' | 'urmatoarea' | 'precedenta' | 'incadreaza' | 'calculeaza' | 'exporta' | 'lista' | 'redenumeste';
const ascultatori = new Set<(c: Cerere) => void>();

export const cere = (c: Cerere) => ascultatori.forEach((f) => f(c));

export function useCereri(raspunsuri: Partial<Record<Cerere, () => void>>) {
  const curente = useRef(raspunsuri);
  useEffect(() => {
    curente.current = raspunsuri;
  });
  useEffect(() => {
    const f = (c: Cerere) => curente.current[c]?.();
    ascultatori.add(f);
    return () => void ascultatori.delete(f);
  }, []);
}
