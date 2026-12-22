import { motion } from 'motion/react';
import { ARC, useNivelAnimatii } from '@/comune/miscare';
import type { RezumatEtaj } from './date';

/** Clădirea văzută din față: fiecare etaj arată câte grinzi sunt verificate. PgUp / PgDn trec la etajul vecin. */
export function Etaje({ etaje, curent, alege }: { etaje: RezumatEtaj[]; curent: string; alege: (etaj: string) => void }) {
  const nivel = useNivelAnimatii();
  return (
    <nav className="etaje" aria-label="Etaje">
      {etaje.map((e) => {
        const descriere = e.total ? `${e.etaj}: ${e.verificate} din ${e.total} verificate${e.cuProbleme ? `, ${e.cuProbleme} nu trec` : ''}` : `${e.etaj}: nicio grindă în proiect`;
        return (
        <button key={e.etaj} type="button" aria-current={e.etaj === curent ? 'true' : undefined} onClick={() => alege(e.etaj)}
          aria-label={descriere} title={descriere}>
          {e.etaj === curent && <motion.i layoutId="etaj-activ" className="activ" transition={nivel === 'complete' ? ARC : { duration: 0 }} />}
          <strong>{e.etaj}</strong>
          <span className="bara-etaj" aria-hidden><b style={{ width: e.total ? `${(100 * e.verificate) / e.total}%` : 0 }} /></span>
          <small>{e.total ? `${e.verificate}/${e.total}` : '–'}{e.cuProbleme > 0 && ' ✕'}</small>
        </button>
        );
      })}
    </nav>
  );
}
