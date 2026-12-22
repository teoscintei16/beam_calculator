import { useLayoutEffect, useRef } from 'react';
import { animate } from 'motion/react';
import { durata, tranzitie } from '../miscare';

/** Un număr care „numără” până la valoarea nouă. `format` hotărăște rotunjirea (vezi formatare.ts). */
export function Cifra({ valoare, format }: { valoare: number | null; format: (v: number | null) => string }) {
  const nod = useRef<HTMLSpanElement>(null);
  const afisata = useRef<number | null>(null);
  const formateaza = useRef(format);
  useLayoutEffect(() => {
    formateaza.current = format;
  });
  useLayoutEffect(() => {
    const scrie = (v: number | null) => {
      afisata.current = v;
      if (nod.current) nod.current.textContent = formateaza.current(v);
    };
    const dela = afisata.current;
    if (valoare === null || !Number.isFinite(valoare) || dela === valoare || durata(0.5) < 0.2) {
      scrie(valoare);
      return;
    }
    const miscare = animate(dela ?? 0, valoare, { ...tranzitie(0.55), onUpdate: scrie, onComplete: () => scrie(valoare) });
    return () => miscare.stop();
  }, [valoare]);
  return <span ref={nod} className="num">{format(valoare)}</span>;
}
