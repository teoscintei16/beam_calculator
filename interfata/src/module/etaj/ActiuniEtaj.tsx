/** Acțiunile din antetul etajului: cele principale la vedere, restul în antet sau în meniu, după lățime. */
import { Download, Link2, Plus, RefreshCw, Sparkles } from 'lucide-react';
import { Buton, Meniu } from '@/comune/ui';
import { useLat } from './lat';

export interface Actiuni {
  leaga?: () => void;
  importa?: { text: string; principal: boolean; oprit: boolean; f: () => void };
  reciteste?: { oprit: boolean; f: () => void };
  propune?: { oprit: boolean; f: () => void };
  grindaNoua: () => void;
  ignorate: () => void;
}

export function ActiuniEtaj({ leaga, importa, reciteste, propune, grindaNoua, ignorate }: Actiuni) {
  const lat = useLat();
  const secundare = (
    <>
      {leaga && (
        <Buton pictograma={<Link2 size={14} />} onClick={leaga}>
          Leagă bare
        </Buton>
      )}
      {reciteste && (
        <Buton
          pictograma={<RefreshCw size={14} />}
          title="Recitește din ETABS grinzile importate ale etajului"
          disabled={reciteste.oprit}
          onClick={reciteste.f}
        >
          Recitește
        </Buton>
      )}
      <Buton pictograma={<Plus size={14} />} title="Ctrl+M" onClick={grindaNoua}>
        Grindă nouă
      </Buton>
    </>
  );
  return (
    <div className="ui-actions">
      {lat && secundare}
      {importa && (
        <Buton
          fel={importa.principal ? 'principal' : 'normal'}
          pictograma={<Download size={14} />}
          disabled={importa.oprit}
          onClick={importa.f}
        >
          {importa.text}
        </Buton>
      )}
      {propune && (
        <Buton
          fel="principal"
          pictograma={<Sparkles size={14} />}
          disabled={propune.oprit}
          onClick={propune.f}
        >
          Propune armarea
        </Buton>
      )}
      <Meniu eticheta="Mai multe">
        {!lat && secundare}
        <Buton fel="discret" onClick={ignorate}>
          Bare ignorate…
        </Buton>
      </Meniu>
    </div>
  );
}
