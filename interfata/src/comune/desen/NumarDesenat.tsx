import { useLayoutEffect, useRef } from 'react';
import { animate } from 'motion/react';
import { raport } from '../formatare';
import { durata, tranzitie } from '../miscare';
import { TextCuIndici } from './TextCuIndici';
import type { NumarDesen } from './tipuri';

/** Un raport din desen care numără până la valoarea nouă (rotunjit în jos, ca peste tot). */
export function NumarDesenat({ numar, marime }: { numar: NumarDesen; marime: number }) {
  const nod = useRef<SVGTSpanElement>(null);
  const afisat = useRef<number | null>(null);
  useLayoutEffect(() => {
    const scrie = (v: number) => {
      afisat.current = v;
      if (nod.current) nod.current.textContent = raport(v);
    };
    const dela = afisat.current;
    if (dela === numar.valoare || durata(0.5) < 0.2) return scrie(numar.valoare);
    const miscare = animate(dela ?? 0, numar.valoare, { ...tranzitie(0.7), onUpdate: scrie, onComplete: () => scrie(numar.valoare) });
    return () => miscare.stop();
  }, [numar.valoare]);
  return (
    <>
      <TextCuIndici text={numar.prefix} marime={marime} />
      <tspan ref={nod}>{raport(numar.valoare)}</tspan>
      {numar.sufix}
    </>
  );
}
