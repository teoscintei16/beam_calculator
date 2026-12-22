/** Ce a schimbat recitirea din ETABS. */
import { ArrowRight } from 'lucide-react';
import { cate, raport } from '@/comune/formatare';
import { Buton, Dialog, Insigna } from '@/comune/ui';
import type { RezumatRecitire } from './date';

export function Recitire({ rezumat, inchide }: { rezumat: RezumatRecitire; inchide: () => void }) {
  const { citite, manuale, erori, schimbate } = rezumat;
  const subtitlu = [
    cate(citite, 'grindă recitită', 'grinzi recitite'),
    manuale ? `${manuale} introduse de mână, neatinse` : '',
    'armarea a rămas',
  ]
    .filter(Boolean)
    .join(' · ');
  return (
    <Dialog
      titlu={schimbate.length ? 'Recitite din ETABS, cu schimbări' : 'Recitite din ETABS'}
      subtitlu={subtitlu}
      inchide={inchide}
      subsol={
        <Buton fel="principal" data-focus onClick={inchide}>
          Am înțeles
        </Buton>
      }
    >
      {!schimbate.length && <p>Rapoartele, stările și geometria grinzilor sunt aceleași.</p>}
      <ul className="recitite">
        {schimbate.map((g) => (
          <li key={g.id}>
            <strong>{g.titlu}</strong>
            <span className="num">
              {raport(g.inainte.raport)}
              <ArrowRight size={12} aria-label="devine" />
              {raport(g.dupa.raport)}
            </span>
            <Insigna stare={g.dupa.stare} />
            {g.geometrie && <small>geometria s-a schimbat</small>}
          </li>
        ))}
      </ul>
      {erori.length > 0 && (
        <div role="alert">
          <strong>{cate(erori.length, 'grindă nu s-a citit', 'grinzi nu s-au citit')}</strong>
          <ul>
            {erori.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </div>
      )}
    </Dialog>
  );
}
