import { type FormEvent, useState } from 'react';
import type { RezumatGrinda } from '@/api/tipuri';
import { useActiune, useOperatie } from '@/api/folosire';
import { cate } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { Buton, Dialog } from '@/comune/ui';
import { peAlteEtaje } from './ordine';

/** Numele propriu al grinzii: „Grinda Ax 5” în loc de „B12 + B13 + B14”. */
export function Redenumire({ g, inchide }: { g: RezumatGrinda; inchide: () => void }) {
  const altele = peAlteEtaje(g, useOperatie('proiect.stare', {}).data?.grinzi ?? []).length;
  const actiune = useActiune('grinda.redenumeste');
  const [nume, setNume] = useState(g.titlu), [toate, setToate] = useState(true);
  const etichete = g.etichete || (g.sursa === 'manual' ? '' : g.titlu);
  const trimite = (nou: string) => {
    if (actiune.isPending) return;
    actiune.mutate({ id: g.id, nume: nou, toate_etajele: toate && altele > 0 }, {
      onSuccess: (n) => {
        inchide();
        if (n > 1) anunta(`Nume schimbat la ${cate(n, 'grindă', 'grinzi')}.`);
      },
      onError: anuntaEroarea,
    });
  };
  const salveaza = (e: FormEvent) => {
    e.preventDefault();
    if (nume.trim()) trimite(nume);
  };
  return (
    <Dialog titlu="Numele grinzii" subtitlu={etichete ? `În ETABS: ${etichete}${g.etaj && ` · ${g.etaj}`}` : g.etaj} inchide={inchide}
      subsol={
        <>
          {g.etichete && <Buton fel="discret" className="la-stanga" onClick={() => trimite('')}>Revino la etichete</Buton>}
          <Buton fel="discret" onClick={inchide}>Renunță</Buton>
          <Buton fel="principal" type="submit" form="redenumire" disabled={!nume.trim() || actiune.isPending}>Salvează numele</Buton>
        </>
      }>
      <form id="redenumire" className="redenumire" onSubmit={salveaza}>
        <label className="ui-field">
          <span>Nume</span>
          <input data-focus className="ui-input" value={nume} placeholder="Grinda Ax 5" maxLength={80} onFocus={(e) => e.target.select()} onChange={(e) => setNume(e.target.value)} />
        </label>
        {altele > 0 && (
          <label className="ui-check">
            <input type="checkbox" checked={toate} onChange={(e) => setToate(e.target.checked)} />
            Și pe celelalte etaje ({cate(altele, 'grindă', 'grinzi')} cu aceleași {etichete ? 'etichete' : 'nume'})
          </label>
        )}
        <p className="ui-note">Numele apare în liste, pe plan, pe schițe și în raport. Recitirea din ETABS îl păstrează.</p>
      </form>
    </Dialog>
  );
}
