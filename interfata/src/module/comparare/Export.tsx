/** Exportul grinzilor alese într-un proiect nou, cu aceleași setări. */
import { Download } from 'lucide-react';
import { useActiune, useOperatie } from '@/api/folosire';
import { cate } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { Buton, Card, Eroare, Gol, Incarcare } from '@/comune/ui';
import { useAlegere } from './alegere';

export function Export() {
  const proiect = useOperatie('proiect.stare', {});
  const grinzi = proiect.data?.grinzi ?? [];
  const bife = useAlegere(grinzi.map((g) => g.id));
  const actiune = useActiune('comparare.exporta');
  if (proiect.error) return <Eroare mesaj={proiect.error.message} />;
  if (!proiect.data) return <Incarcare eticheta="Se încarcă proiectul" />;
  if (!grinzi.length) return <Gol titlu="Proiectul nu are grinzi">Adaugă sau importă întâi o grindă.</Gol>;
  const exporta = async () => {
    try {
      const r = await actiune.mutateAsync({ ids: bife.alese });
      if (r) anunta(`Exportate ${cate(r.grinzi, 'grindă', 'grinzi')}: ${r.cale}`);
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  return (
    <Card titlu="Grinzile proiectului" faraSpatiu>
      <div className="comparare-bife">
        <Buton mic fel="discret" onClick={bife.toate}>
          Toate
        </Buton>
        <Buton mic fel="discret" onClick={bife.niciuna}>
          Niciuna
        </Buton>
      </div>
      <ul>
        {grinzi.map((g) => (
          <li key={g.id} className="comparare-rand" data-ales={bife.este(g.id)}>
            <label className="ui-check">
              <input type="checkbox" checked={bife.este(g.id)} onChange={() => bife.comuta(g.id)} />
              <strong>{g.titlu}</strong>
            </label>
            <span className="comparare-date num">
              {g.etaj && `etaj ${g.etaj} · `}
              {cate(g.deschideri.length, 'deschidere', 'deschideri')} · {g.sectiune}
            </span>
          </li>
        ))}
      </ul>
      <div className="comparare-subsol">
        <p className="ui-note">
          Proiectul nou păstrează modelul ETABS, combinațiile, regulile și datele pentru raport. Grinzile
          legate prin transferuri se includ automat.
        </p>
        <Buton
          fel="principal"
          pictograma={<Download size={14} />}
          disabled={!bife.alese.length || actiune.isPending}
          onClick={() => void exporta()}
        >
          Exportă ({bife.alese.length})…
        </Buton>
      </div>
    </Card>
  );
}
