import { AnimatePresence, motion } from 'motion/react';
import { ArrowLeft } from 'lucide-react';
import type { DetaliiGrinda } from '@/api/tipuri';
import { panou as miscarePanou } from '@/comune/miscare';
import { Buton } from '@/comune/ui';
import { Indici, textCheie } from '@/comune/desen';
import { avertizari, eReazem, numeFata } from '../date';
import { PanouPropunere } from '../propunere/PanouPropunere';
import type { Propunere } from '../propunere/usePropunere';
import { DinReazem } from '../redistribuiri/DinReazem';
import { PanouRedistribuiri } from '../redistribuiri/PanouRedistribuiri';
import { useRedistribuiri } from '../redistribuiri/useRedistribuiri';
import type { Ecran } from '../useStareEcran';
import { DateDeschidere, Materiale } from './PanouDate';
import { PanouArmare } from './PanouArmare';
import { PanouEtrieri } from './PanouEtrieri';
import { Sectiune } from './Sectiune';

/** Panoul din dreapta: arată ce s-a ales pe schiță; fără alegere, datele grinzii sau ale deschiderii. */
export function Panou({ detalii, ecran, propunere }: { detalii: DetaliiGrinda; ecran: Ecran; propunere: Propunere }) {
  const redistribuiri = useRedistribuiri(detalii, ecran);
  const { aleasa, deschidere, panou } = ecran;
  const { cheie, titlu, continut } = alege();
  const inapoi = panou !== 'context' ? () => { propunere.renunta(); ecran.deschidePanoul('context'); } : aleasa ? () => ecran.alege(null) : null;
  return (
    <aside className="panou-grinda" aria-label={titlu} onKeyDown={(e) => e.key === 'Escape' && inapoi?.()}>
      <header>
        {inapoi && <Buton fel="discret" mic pictograma={<ArrowLeft size={14} />} aria-label="Înapoi la datele grinzii" onClick={inapoi} />}
        <h2>{titlu}</h2>
      </header>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div key={cheie} className="panou-continut" variants={miscarePanou} initial="intra" animate="aici" exit="iese"
          ref={(nod) => { if (ecran.cuFocus) (nod?.querySelector<HTMLElement>('[data-focus]') ?? nod?.querySelector<HTMLElement>('input, select, button'))?.focus(); }}>
          {continut}
        </motion.div>
      </AnimatePresence>
    </aside>
  );

  function alege() {
    if (panou === 'propunere')
      return { cheie: 'propunere', titlu: 'Armarea propusă', continut: <PanouPropunere p={propunere} detalii={detalii} inchide={() => ecran.deschidePanoul('context')} /> };
    if (panou === 'redistribuiri')
      return { cheie: 'redistribuiri', titlu: 'Redistribuiri', continut: <PanouRedistribuiri detalii={detalii} /> };
    if (aleasa) {
      const i = aleasa.deschidere, k = aleasa.sectiune;
      const cheie = textCheie(aleasa.rol === 'raport' ? { ...aleasa, rol: 'armare' } : aleasa);
      if (aleasa.rol === 'etrieri' || aleasa.rol === 'inclinate')
        return { cheie: `etrieri-${i}`, titlu: `Etrieri, deschiderea ${i + 1}`, continut: <PanouEtrieri detalii={detalii} deschidere={i} /> };
      if (aleasa.rol === 'factor')
        return { cheie: 'factor', titlu: 'Momentele din seism', continut: <PanouRedistribuiri detalii={detalii} /> };
      if ((aleasa.rol === 'delta' || aleasa.rol === 'reazem') && eReazem(k))
        return { cheie, titlu: `Redistribuire, ${numeFata({ deschidere: i, sectiune: k })}`, continut: <DinReazem detalii={detalii} fata={{ deschidere: i, sectiune: k }} redistribuiri={redistribuiri} /> };
      if (k) return { cheie, titlu: numeFata({ deschidere: i, sectiune: k }), continut: <PanouArmare detalii={detalii} deschidere={i} sectiune={k} cuFocus={ecran.cuFocus} redistribuiri={redistribuiri} /> };
    }
    return deschidere === null
      ? { cheie: 'materiale', titlu: 'Datele grinzii', continut: <><Atentionari detalii={detalii} deschidere={null} /><Materiale detalii={detalii} /><Informative detalii={detalii} deschidere={null} /></> }
      : { cheie: `date-${deschidere}`, titlu: `Deschiderea ${deschidere + 1}`, continut: <><Atentionari detalii={detalii} deschidere={deschidere} /><DateDeschidere detalii={detalii} deschidere={deschidere} />{detalii.deschideri.length === 1 && <Materiale detalii={detalii} />}<Informative detalii={detalii} deschidere={deschidere} /></> };
  }
}

function Atentionari({ detalii, deschidere }: { detalii: DetaliiGrinda; deschidere: number | null }) {
  const { importante } = avertizari(detalii, deschidere);
  if (!importante.length) return null;
  return <Sectiune titlu={`Atenționări (${importante.length})`}><Lista lista={importante} /></Sectiune>;
}
function Informative({ detalii, deschidere }: { detalii: DetaliiGrinda; deschidere: number | null }) {
  const { informative } = avertizari(detalii, deschidere);
  if (!informative.length) return null;
  return (
    <details className="ui-details panou-sectiune">
      <summary>Informative ({informative.length})</summary>
      <Lista lista={informative} />
    </details>
  );
}
const Lista = ({ lista }: { lista: { unde: string; text: string }[] }) => (
  <ul className="note">{lista.map((a, i) => <li key={i}><b>{a.unde}</b> <Indici text={a.text} /></li>)}</ul>
);
