import { motion } from 'motion/react';
import { Rows3 } from 'lucide-react';
import type { DeschidereGrinda, DetaliiGrinda } from '@/api/tipuri';
import { clase } from '@/comune/clase';
import { raport } from '@/comune/formatare';
import { element } from '@/comune/miscare';
import { Cifra, Insigna } from '@/comune/ui';
import { VERIFICARI } from '@/comune/formatare';
import type { Ecran } from './useStareEcran';

/** Deschiderile grinzii și starea lor; prima intrare arată toată grinda. */
export function Deschideri({ detalii, ecran }: { detalii: DetaliiGrinda; ecran: Ecran }) {
  const { deschideri } = detalii;
  return (
    <nav className="deschideri" aria-label="Deschiderile grinzii">
      {deschideri.length > 1 && (
        <button type="button" className="toata" aria-current={ecran.deschidere === null || undefined} onClick={() => ecran.arata(null)}>
          <Rows3 size={14} aria-hidden />
          <strong>Toată grinda</strong>
          <small>{detalii.rezumat.lungime.toFixed(2)} m</small>
        </button>
      )}
      {deschideri.map((d, i) => (
        <motion.button key={d.index} type="button" variants={element} initial="intra" animate="aici" custom={i}
          aria-current={ecran.deschidere === i || undefined} className={clase('deschidere', d.stare)} onClick={() => ecran.arata(i)}>
          <span><strong>D{d.index}</strong> <em>{d.eticheta !== `D${d.index}` && d.eticheta}</em></span>
          <Insigna stare={d.stare} faraText />
          <small className="geometrie">{d.b} × {d.h} · {d.L.toFixed(2)} m</small>
          <small>{d.verificare && VERIFICARI[d.verificare]}</small>
          <small className="raport-mic"><Cifra valoare={d.raport} format={raport} /></small>
          <Proportie d={d} />
        </motion.button>
      ))}
    </nav>
  );
}

/** Bara raportului cel mai mic al deschiderii (din verificarea scrisă lângă el): linia de la mijloc e 1.00. */
function Proportie({ d }: { d: DeschidereGrinda }) {
  const x = d.raport === null ? 0 : Math.min(d.raport / 2, 1);
  return <i className="proportie" aria-hidden><b style={{ transform: `scaleX(${x})` }} /></i>;
}
