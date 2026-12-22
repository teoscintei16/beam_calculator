import { Check, PlugZap, RefreshCw, Unplug } from 'lucide-react';
import { useActiune, useLucrare, useOperatie } from '@/api/folosire';
import { clase } from '@/comune/clase';
import { numeFisier } from '@/comune/formatare';
import { mergiLa } from '@/comune/navigare';
import { anuntaEroarea } from '@/comune/notificari';
import { Buton, Card, Eroare, Gol, Incarcare } from '@/comune/ui';

/** ETABS-urile pornite. Alegi tu instanța: două pot avea deschis același nume de fișier. */
export function Instante({ evidentiata }: { evidentiata: boolean }) {
  const instante = useOperatie('etabs.instante', {});
  const stare = useOperatie('etabs.stare', {});
  const conecteaza = useLucrare('etabs.conecteaza');
  const deconecteaza = useActiune('etabs.deconecteaza');
  const leaga = async (pid: number) => {
    try {
      if (await conecteaza.porneste({ pid })) mergiLa('etaj');
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  const conectat = stare.data?.conectat ? stare.data : null;
  return (
    <div className={clase('start-instante', evidentiata && 'evidentiata')}>
      <Card titlu="ETABS" detaliu="Citirea nu modifică modelul." faraSpatiu
        actiune={<Buton mic fel="discret" pictograma={<RefreshCw size={13} />} aria-label="Caută din nou instanțele" onClick={() => void instante.refetch()} />}>
        {instante.isPending && <Incarcare randuri={2} />}
        {instante.error && <Eroare mesaj={instante.error.message} />}
        {instante.data?.length === 0 && <Gol pictograma={<Unplug size={22} />} titlu="ETABS nu este pornit">Deschide modelul în ETABS, apoi caută din nou.</Gol>}
        <ul className="start-lista">
          {instante.data?.map((i) => {
            const activa = conectat?.pid === i.pid;
            return (
              <li key={i.pid}>
                <button type="button" disabled={conecteaza.ruleaza} aria-pressed={activa} onClick={() => (activa ? mergiLa('etaj') : void leaga(i.pid))}>
                  {activa ? <Check size={16} aria-hidden /> : <PlugZap size={16} aria-hidden />}
                  <span>
                    <strong>{activa && conectat ? numeFisier(conectat.fisier) : i.fisier || i.titlu || 'Model fără nume'}</strong>
                    <small title={activa ? conectat?.fisier : i.titlu}>{activa && conectat ? conectat.fisier : `ETABS ${i.versiune || ''} · proces ${i.pid}`}</small>
                  </span>
                  <time>{activa ? 'conectat' : 'conectează'}</time>
                </button>
                {activa && <Buton mic fel="discret" pictograma={<Unplug size={13} />} aria-label="Deconectează" onClick={() => deconecteaza.mutate({})} />}
              </li>
            );
          })}
        </ul>
      </Card>
    </div>
  );
}
