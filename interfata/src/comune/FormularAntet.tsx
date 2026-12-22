/** Datele lucrării pentru antetul și cartușul raportului, editate pe loc. Se salvează în proiect. */
import { useState } from 'react';
import { useActiune, useClient, useOperatie } from '@/api/folosire';
import { anunta, anuntaEroarea } from './notificari';
import { Buton, Card, Eroare, Incarcare } from './ui';

export function FormularAntet({
  titlu,
  detaliu,
  arata = () => true,
}: {
  titlu: string;
  detaliu?: string;
  /** Câmpurile de arătat (folosit de căutare). */
  arata?: (eticheta: string) => boolean;
}) {
  const antet = useOperatie('raport.antet', {});
  const client = useClient();
  const { mutateAsync, isPending } = useActiune('raport.seteaza_antet');
  const [ciorna, setCiorna] = useState<Record<string, string>>({});
  const [implicite, setImplicite] = useState(false);
  if (antet.error) return <Eroare mesaj={antet.error.message} />;
  if (!antet.data) return <Incarcare randuri={3} eticheta="Se încarcă datele lucrării" />;
  const campuri = antet.data.filter((c) => arata(c.eticheta));
  if (!campuri.length) return null;
  const schimbat = implicite || antet.data.some((c) => c.cheie in ciorna && ciorna[c.cheie] !== c.valoare);
  const salveaza = async () => {
    try {
      const nou = await mutateAsync({ valori: ciorna, ca_implicite: implicite });
      client.setQueryData(['raport.antet', {}], nou);
      setCiorna({});
      setImplicite(false);
      anunta('Datele lucrării au fost salvate.');
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  return (
    <Card titlu={titlu} detaliu={detaliu}>
      <form
        className="ui-fieldset"
        onSubmit={(e) => {
          e.preventDefault();
          void salveaza();
        }}
      >
        <div className="ui-form-grid">
          {campuri.map((c) => (
            <label key={c.cheie} className="ui-field">
              <span>{c.eticheta}</span>
              <input
                value={ciorna[c.cheie] ?? c.valoare}
                placeholder={c.implicit}
                onChange={(e) => setCiorna({ ...ciorna, [c.cheie]: e.target.value })}
              />
            </label>
          ))}
        </div>
        <label className="ui-check">
          <input type="checkbox" checked={implicite} onChange={(e) => setImplicite(e.target.checked)} />
          Folosește și ca implicite pentru proiectele noi
        </label>
        <div className="ui-actions">
          <Buton type="submit" fel="principal" disabled={!schimbat || isPending}>
            Salvează datele
          </Buton>
        </div>
      </form>
    </Card>
  );
}
