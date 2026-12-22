import { useState } from 'react';
import type { DetaliiGrinda } from '@/api/tipuri';
import { useActiune, useOperatie } from '@/api/folosire';
import { cate, numar } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { Buton, Eroare, Incarcare } from '@/comune/ui';
import { type Fata, numeFata } from '../date';
import { CampNumar } from '../panou/CampNumar';
import { Sectiune } from '../panou/Sectiune';

/** Transferul ales de mână: reazemul care cedează, grinzile vecine care preiau și cât. */
export function Transfer({ detalii }: { detalii: DetaliiGrinda }) {
  const fete = detalii.deschideri.flatMap((_, deschidere) => (['st', 'dr'] as Fata[]).map((sectiune) => ({ deschidere, sectiune })));
  const [ales, setAles] = useState<number | null>(null);
  return (
    <Sectiune titlu="Alege grinzile care preiau">
      <select className="ui-select" value={ales ?? ''} aria-label="Reazemul care cedează" onChange={(e) => setAles(Number(e.target.value))}>
        <option value="" disabled>Reazemul care cedează</option>
        {fete.map((f, i) => <option key={i} value={i}>{numeFata(f)}</option>)}
      </select>
      {ales !== null && fete[ales] && <Candidati key={ales} id={detalii.rezumat.id} {...fete[ales]} />}
    </Sectiune>
  );
}

function Candidati({ id, deschidere, sectiune }: { id: string; deschidere: number; sectiune: Fata }) {
  const { data, error } = useOperatie('redistribuiri.candidati', { id, deschidere, fata: sectiune }, { pastreaza: false });
  const transfera = useActiune('redistribuiri.transfera');
  const [spre, setSpre] = useState<string[]>([]);
  const [reducere, setReducere] = useState<number | null>(null);
  if (error) return <Eroare mesaj={error.message} />;
  if (!data) return <Incarcare randuri={3} />;
  if (data.candidati.length === 0) return <p className="ui-note">Nu există grinzi aliniate sau paralele care să preia.</p>;
  const cat = reducere ?? data.reducere_necesara * 100;
  const scrie = () => transfera.mutate({ id, deschidere, fata: sectiune, spre, reducere: cat / 100 }, {
    onSuccess: (r) => anunta(`${r.mesaj} · ${cate(r.grinzi.length, 'grindă recalculată', 'grinzi recalculate')}`), onError: anuntaEroarea,
  });
  return (
    <>
      <ul className="candidati">
        {data.candidati.map((c) => (
          <li key={c.cheie}>
            <label className="ui-check">
              <input type="checkbox" checked={spre.includes(c.cheie)} disabled={c.rezerva <= 0}
                onChange={(e) => setSpre(e.target.checked ? [...spre, c.cheie] : spre.filter((x) => x !== c.cheie))} />
              <span>{c.eticheta}<small>{c.tip === 'plan' ? 'în plan' : 'pe verticală'} · rezervă {numar(c.rezerva, 0)} kNm</small></span>
            </label>
          </li>
        ))}
      </ul>
      <CampNumar eticheta="Reducerea momentului" unitate="%" valoare={Math.round(cat * 10) / 10} scrie={setReducere} />
      <p className="ui-note">Factorul momentelor: {data.factor.toFixed(3)} acum, cel puțin {data.factor_minim.toFixed(3)} după reguli. Armătura rămâne cea de acum; după transfer, propune din nou armarea.</p>
      <Buton fel="principal" disabled={spre.length === 0 || cat <= 0 || transfera.isPending} onClick={scrie}>Transferă</Buton>
    </>
  );
}
