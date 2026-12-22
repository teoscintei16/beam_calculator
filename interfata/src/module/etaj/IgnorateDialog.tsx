/** Barele ignorate ale proiectului: șabloane și secțiunile bifate din model. */
import { useState } from 'react';
import { useActiune, useOperatie } from '@/api/folosire';
import type { Da } from '@/api/punte';
import { cate } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { Buton, Dialog, Eroare, Incarcare } from '@/comune/ui';
import { dupaSablon } from './date';

export function IgnorateDialog({ inchide }: { inchide: () => void }) {
  const { data, error } = useOperatie('etaj.ignorate', {}, { pastreaza: false });
  if (data) return <Formular date={data} inchide={inchide} />;
  return (
    <Dialog titlu="Bare ignorate" inchide={inchide}>
      {error ? <Eroare mesaj={error.message} /> : <Incarcare eticheta="Se citesc barele ignorate" />}
    </Dialog>
  );
}

function Formular({ date, inchide }: { date: Da<'etaj.ignorate'>; inchide: () => void }) {
  const salveaza = useActiune('etaj.seteaza_ignorate');
  const exacta = (s: string) => date.sectiuni.some((x) => x.nume.toLowerCase() === s.toLowerCase());
  const [text, setText] = useState(() => date.sabloane.filter((s) => !exacta(s)).join(', '));
  const [bifate, setBifate] = useState<ReadonlySet<string>>(
    () => new Set(date.sectiuni.filter((x) => x.ignorata).map((x) => x.nume)),
  );
  const sabloane = text
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  const comuta = (nume: string) => {
    const nou = new Set(bifate);
    if (!nou.delete(nume)) nou.add(nume);
    setBifate(nou);
  };
  const aplica = () => {
    const alese = date.sectiuni
      .map((x) => x.nume)
      .filter((nume) => bifate.has(nume) && !dupaSablon(nume, sabloane));
    salveaza.mutate(
      { sabloane: [...sabloane, ...alese] },
      {
        onSuccess: () => {
          inchide();
          anunta('Barele ignorate au fost schimbate.');
        },
        onError: anuntaEroarea,
      },
    );
  };
  return (
    <Dialog
      titlu="Bare ignorate"
      subtitlu="Nu se calculează: rămân doar legături (de exemplu centurile „dummy” peste pereți)."
      inchide={inchide}
      subsol={
        <>
          <Buton fel="discret" onClick={inchide}>
            Renunță
          </Buton>
          <Buton fel="principal" disabled={salveaza.isPending} onClick={aplica}>
            Aplică
          </Buton>
        </>
      }
    >
      <label className="ui-field">
        <span>Șabloane, separate prin virgulă (secțiunea sau eticheta)</span>
        <input
          data-focus
          value={text}
          placeholder="dummy*, *rigid*"
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      {date.sectiuni.length ? (
        <fieldset className="ui-fieldset ignorate-sectiuni">
          <legend>Secțiunile grinzilor din model</legend>
          {date.sectiuni.map((x) => {
            const deSablon = dupaSablon(x.nume, sabloane);
            return (
              <label key={x.nume} className="ui-check">
                <input
                  type="checkbox"
                  checked={deSablon || bifate.has(x.nume)}
                  disabled={deSablon}
                  onChange={() => comuta(x.nume)}
                />
                {x.nume} ({cate(x.bare, 'bară', 'bare')}){deSablon && ', prin șablon'}
              </label>
            );
          })}
        </fieldset>
      ) : (
        <p className="ui-note">Conectează ETABS ca să alegi secțiunile din model.</p>
      )}
    </Dialog>
  );
}
