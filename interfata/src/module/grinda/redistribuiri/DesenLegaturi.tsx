/** Desenul redistribuirii între grinzi: mic în panou, mare (cu zoom) în dialog. Clic pe altă grindă = o deschide. */
import { useCallback, useState } from 'react';
import { Maximize, Maximize2, Minus, Plus } from 'lucide-react';
import type { DesenLegaturi as Date, LocEcran } from '@/api/tipuri';
import { useOperatie } from '@/api/folosire';
import { type CheieDesen, DesenArmare } from '@/comune/desen';
import { mergiLa } from '@/comune/navigare';
import { Buton, Dialog, Eroare, Incarcare } from '@/comune/ui';
import { useVedere } from '@/comune/vedere';
import { type DirectieLegaturi, numeLegata, rezumatLegaturi } from './cuvinte';
import './legaturi.css';

/** Locul din panoul din dreapta, în px. */
export const PANOU: LocEcran = { latime: 270, inaltime: 280 };
const DIALOG: LocEcran = { latime: 960, inaltime: 540 };
const TITLURI = { plan: 'Redistribuire în plan', verticala: 'Redistribuire pe verticală' } as const;

interface Cere {
  id: string;
  directie: DirectieLegaturi;
  /** Ce ar face analiza sau ce e scris deja în proiect. */
  sursa: 'analiza' | 'proiect';
}

/** Rezumatul și desenul. */
export function DesenLegaturi(cere: Cere) {
  const { data, error } = useOperatie('redistribuiri.desen', { ...cere, loc: PANOU, compact: true }, { pastreaza: false });
  const [mare, setMare] = useState(false);
  if (error) return <Eroare mesaj={error.message} />;
  if (!data) return <Incarcare randuri={3} />;
  const { x, y, latime, inaltime } = data.desen.limite;
  return (
    <figure className="legaturi">
      {data.mutat > 0 && <figcaption>{rezumatLegaturi(data, cere.directie)}</figcaption>}
      <svg viewBox={`${x} ${y} ${latime} ${inaltime}`} role="group" aria-label={data.desen.titlu}>
        <Continut date={data} directie={cere.directie} />
      </svg>
      <Buton fel="discret" mic pictograma={<Maximize2 size={13} />} onClick={() => setMare(true)}>Mărește desenul</Buton>
      {mare && <Mare {...cere} inchide={() => setMare(false)} />}
    </figure>
  );
}

function Mare({ inchide, ...cere }: Cere & { inchide: () => void }) {
  const { data, error } = useOperatie('redistribuiri.desen', { ...cere, loc: DIALOG });
  return (
    <Dialog titlu={TITLURI[cere.directie]} subtitlu={data && rezumatLegaturi(data, cere.directie)} marime="wide" inchide={inchide}>
      {error ? <Eroare mesaj={error.message} /> : data ? <CuZoom date={data} directie={cere.directie} inchide={inchide} /> : <Incarcare randuri={6} />}
    </Dialog>
  );
}

function CuZoom({ date, directie, inchide }: { date: Date; directie: DirectieLegaturi; inchide: () => void }) {
  const { x, y, latime, inaltime } = date.desen.limite;
  const vedere = useVedere([x, y, latime, inaltime], { margine: 8 });
  return (
    <div className="legaturi legaturi-mare">
      <svg ref={vedere.svg} role="group" aria-label={date.desen.titlu}>
        <g ref={vedere.continut}><Continut date={date} directie={directie} deschide={inchide} aTras={vedere.aTras} /></g>
      </svg>
      <div className="schita-unelte" role="toolbar" aria-label="Vederea desenului">
        <Buton fel="discret" mic pictograma={<Minus size={14} />} aria-label="Micșorează" onClick={() => vedere.mareste(1 / 1.35)} />
        <Buton fel="discret" mic pictograma={<Maximize size={13} />} aria-label="Încadrează tot" onClick={() => vedere.incadreaza()} />
        <Buton fel="discret" mic pictograma={<Plus size={14} />} aria-label="Mărește" onClick={() => vedere.mareste(1.35)} />
      </div>
    </div>
  );
}

function Continut({ date, directie, deschide, aTras }: { date: Date; directie: DirectieLegaturi; deschide?: () => void; aTras?: () => boolean }) {
  const { grinzi, aleasa } = date;
  const alege = useCallback((c: CheieDesen, dinTastatura: boolean) => {
    if (c.deschidere === aleasa || (!dinTastatura && aTras?.())) return;
    deschide?.();
    mergiLa('grinda', { id: grinzi[c.deschidere].id });
  }, [grinzi, aleasa, deschide, aTras]);
  const descrie = useCallback((c: CheieDesen, text: string) =>
    `${numeLegata(grinzi[c.deschidere], directie)}: ${text}${c.deschidere === aleasa ? '' : '. Deschide grinda'}`, [grinzi, aleasa, directie]);
  return <DesenArmare desen={date.desen} alege={alege} descrie={descrie} />;
}
