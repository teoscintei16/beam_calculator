/** Toate avertizările proiectului, pe grinzi, cu filtre pe gravitate și etaj. */
import { useState } from 'react';
import { CircleCheck, FilterX } from 'lucide-react';
import { useOperatie } from '@/api/folosire';
import { mergiLa } from '@/comune/navigare';
import { Buton, Eroare, Gol, Incarcare, Segmente } from '@/comune/ui';
import { FORME, type Gravitate, GRAVITATI } from './gravitati';
import { ListaAvertizari } from './ListaAvertizari';
import './avertizari.css';

export function EcranAvertizari() {
  const [etaj, setEtaj] = useState<string | null>(null);
  const [gravitate, setGravitate] = useState<Gravitate | 'toate'>('toate');
  const { data, error, refetch } = useOperatie('avertizari.lista', { etaj });
  if (error)
    return (
      <Eroare mesaj={error.message} actiune={<Buton onClick={() => void refetch()}>Reîncearcă</Buton>} />
    );
  if (!data) return <Incarcare eticheta="Se adună avertizările" />;

  const total = GRAVITATI.reduce((n, g) => n + data.totaluri[g], 0);
  const grupuri = data.grupuri.filter((g) => gravitate === 'toate' || g.gravitate === gravitate);
  const variante = [
    ['toate', `Toate (${total})`] as const,
    ...GRAVITATI.map((g) => [g, `${FORME[g].multe} (${data.totaluri[g]})`] as const),
  ];
  return (
    <div className="avertizari">
      <header>
        <h1>Avertizări</h1>
        <Segmente eticheta="Gravitate" valoare={gravitate} variante={variante} schimba={setGravitate} />
        <select
          className="ui-select"
          aria-label="Etaj"
          value={etaj ?? ''}
          onChange={(e) => setEtaj(e.target.value || null)}
        >
          <option value="">Toate etajele</option>
          {data.etaje.map((e) => (
            <option key={e} value={e}>
              Etaj {e}
            </option>
          ))}
        </select>
      </header>
      {!total && !etaj ? (
        <Gol
          pictograma={<CircleCheck size={32} aria-hidden />}
          titlu="Nicio avertizare"
          actiune={<Buton onClick={() => mergiLa('etaj')}>Mergi la etaj</Buton>}
        >
          Proiectul nu are probleme de semnalat. Dacă nu are încă grinzi, adaugă-le din ecranul etajului.
        </Gol>
      ) : !grupuri.length ? (
        <Gol
          pictograma={<FilterX size={32} aria-hidden />}
          titlu="Nimic pentru filtrele alese"
          actiune={
            <Buton
              onClick={() => {
                setGravitate('toate');
                setEtaj(null);
              }}
            >
              Șterge filtrele
            </Buton>
          }
        />
      ) : (
        <ListaAvertizari grupuri={grupuri} restrange={gravitate === 'toate'} />
      )}
    </div>
  );
}
