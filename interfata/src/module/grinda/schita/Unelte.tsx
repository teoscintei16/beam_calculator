import { Layers, Maximize, Minus, Plus } from 'lucide-react';
import { useActiune, useOperatie } from '@/api/folosire';
import { STRATURI_COMUTABILE } from '@/comune/desen';
import { anuntaEroarea } from '@/comune/notificari';
import { Buton, Comutator, Meniu } from '@/comune/ui';
import type { Vedere } from '@/comune/vedere';

const TOATE = [...STRATURI_COMUTABILE, { setare: 'desen.sectiuni', nume: 'Secțiuni 1-1, 2-2, 3-3' }];

export function Unelte({ vedere }: { vedere: Pick<Vedere, 'mareste' | 'incadreaza'> }) {
  return (
    <div className="schita-unelte" role="toolbar" aria-label="Vederea schiței">
      <Buton fel="discret" mic pictograma={<Minus size={14} />} aria-label="Micșorează" onClick={() => vedere.mareste(1 / 1.35)} />
      <Buton fel="discret" mic pictograma={<Maximize size={13} />} aria-label="Încadrează tot" title="Încadrează tot (0)" onClick={() => vedere.incadreaza()} />
      <Buton fel="discret" mic pictograma={<Plus size={14} />} aria-label="Mărește" onClick={() => vedere.mareste(1.35)} />
      <i aria-hidden />
      <Straturi />
    </div>
  );
}

function Straturi() {
  const setari = useOperatie('aplicatie.stare', {}).data?.setari;
  const seteaza = useActiune('setari.seteaza');
  return (
    <Meniu eticheta={<><Layers size={14} aria-hidden /> Straturi</>}>
      {TOATE.map(({ setare, nume }) => (
        // meniul rămâne deschis: se pot schimba mai multe straturi la rând
        <label key={setare} className="strat" onClick={(e) => e.stopPropagation()}>
          <span>{nume}</span>
          <Comutator eticheta={nume} activ={setari?.[setare] !== false} schimba={(valoare) => seteaza.mutate({ cheie: setare, valoare }, { onError: anuntaEroarea })} />
        </label>
      ))}
    </Meniu>
  );
}
