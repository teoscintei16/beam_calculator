import { useCallback, useRef } from 'react';
import { RulerDimensionLine } from 'lucide-react';
import type { DetaliiGrinda } from '@/api/tipuri';
import { useOperatie } from '@/api/folosire';
import type { Parametri } from '@/comune/navigare';
import { mergiLa } from '@/comune/navigare';
import { Buton, Eroare, Gol, Incarcare } from '@/comune/ui';
import { Antet } from './Antet';
import { Deschideri } from './Deschideri';
import './grinda.css';
import { GrindaNoua } from './GrindaNoua';
import { Panou } from './panou/Panou';
import { usePropunere } from './propunere/usePropunere';
import { Rezultate } from './Rezultate';
import { Schita } from './schita/Schita';
import { useDesen } from './schita/useDesen';
import { useLocEcran } from './schita/useLocEcran';
import { useStareEcran } from './useStareEcran';

/** Ecranul unei grinzi. Fără `id`, deschide prima grindă din proiect. */
export function EcranGrinda({ parametri }: { parametri: Parametri }) {
  const proiect = useOperatie('proiect.stare', {});
  const grinzi = proiect.data?.grinzi ?? [];
  const id = grinzi.find((g) => g.id === parametri.id)?.id ?? (parametri.id === undefined ? grinzi[0]?.id : undefined);
  const detalii = useOperatie('grinda.detalii', { id: id ?? '' }, { activ: !!id });
  if (proiect.error) return <Eroare mesaj={proiect.error.message} />;
  if (!proiect.data) return <Incarcare randuri={8} eticheta="Se încarcă grinda" />;
  if (!id)
    return grinzi.length ? (
      <Gol pictograma={<RulerDimensionLine size={28} />} titlu="Grinda nu mai este în proiect" actiune={<Buton onClick={() => mergiLa('grinda')}>Deschide prima grindă</Buton>}>
        A fost ștearsă sau înlocuită la un import.
      </Gol>
    ) : <GrindaNoua />;
  if (detalii.error) return <div className="mesaj-ecran"><Eroare mesaj={detalii.error.message} actiune={<Buton mic onClick={() => void detalii.refetch()}>Încearcă din nou</Buton>} /></div>;
  // la trecerea între grinzi, datele celei vechi rămân până sosesc cele noi
  if (!detalii.data) return <Incarcare randuri={8} eticheta="Se încarcă grinda" />;
  return <Grinda key={detalii.data.rezumat.id} detalii={detalii.data} />;
}

function Grinda({ detalii }: { detalii: DetaliiGrinda }) {
  const id = detalii.rezumat.id;
  const { module, setari } = useOperatie('aplicatie.stare', {}).data ?? {};
  const ecran = useStareEcran(detalii.deschideri.length, !!module && module.diagrame !== false);
  const { deschidePanoul } = ecran;
  const propunere = usePropunere(id, useCallback(() => deschidePanoul('context'), [deschidePanoul]));
  const locul = useRef<HTMLDivElement>(null);
  const { desen, eroare } = useDesen(id, ecran.strat, ecran.deschidere, setari?.['desen.sectiuni'] !== false, propunere.previzualizare, useLocEcran(locul));
  return (
    <div className="ecran-grinda">
      <Antet detalii={detalii} ecran={ecran} propunere={propunere} />
      <Deschideri detalii={detalii} ecran={ecran} />
      <div className="mijloc">
        <div className="loc-schita" ref={locul}>
        {eroare && <div className="mesaj-ecran"><Eroare mesaj={eroare.message} /></div>}
        {!eroare && !desen && <Incarcare randuri={6} eticheta="Se desenează" />}
        {!eroare && desen && (
          <Schita desen={desen} detalii={detalii} ecran={ecran} schimbate={propunere.schimbate} lucreaza={propunere.ruleaza}>
            {propunere.schimbate && <p className="eticheta-previzualizare" role="status">{propunere.arata === 'propus' ? `Previzualizare: varianta ${propunere.varianta + 1}, neaplicată` : 'Armătura de acum'}</p>}
          </Schita>
        )}
        </div>
        <Rezultate detalii={detalii} aleasa={ecran.aleasa} alege={ecran.alege} />
      </div>
      <Panou detalii={detalii} ecran={ecran} propunere={propunere} />
    </div>
  );
}
