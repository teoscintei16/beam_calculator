/** Grindă introdusă de mână, cu deschideri egale; după adăugare se deschide. */
import { type FormEvent, useState } from 'react';
import { useActiune, useOperatie } from '@/api/folosire';
import { mergiLa } from '@/comune/navigare';
import { anuntaEroarea } from '@/comune/notificari';
import { Buton, Dialog } from '@/comune/ui';

const numar = (text: string) => Number(text.trim().replace(',', '.'));

export function GrindaNouaDialog({ etaj, inchide }: { etaj: string; inchide: () => void }) {
  const proiect = useOperatie('proiect.stare', {}).data;
  const adauga = useActiune('grinda.adauga_manuala');
  const [d, setD] = useState({ titlu: '', etaj, numar: '1', lungime: '5' });
  const n = numar(d.numar);
  const lungime = numar(d.lungime);
  const valid = !!d.titlu.trim() && Number.isInteger(n) && n >= 1 && n <= 20 && lungime > 0;
  const trimite = (e?: FormEvent) => {
    e?.preventDefault();
    if (!valid || adauga.isPending) return;
    adauga.mutate(
      { titlu: d.titlu, etaj: d.etaj, numar: n, lungime },
      {
        onSuccess: (g) => {
          inchide();
          mergiLa('grinda', { id: g.id });
        },
        onError: anuntaEroarea,
      },
    );
  };
  const camp = (k: keyof typeof d, eticheta: string, alte?: React.InputHTMLAttributes<HTMLInputElement>) => (
    <label className="ui-field">
      <span>{eticheta}</span>
      <input {...alte} value={d[k]} onChange={(e) => setD({ ...d, [k]: e.target.value })} />
    </label>
  );
  return (
    <Dialog
      titlu="Grindă nouă"
      subtitlu="Introdusă de mână, cu deschideri egale."
      inchide={inchide}
      subsol={
        <>
          <Buton fel="discret" onClick={inchide}>
            Renunță
          </Buton>
          <Buton fel="principal" disabled={!valid || adauga.isPending} onClick={() => trimite()}>
            Adaugă grinda
          </Buton>
        </>
      }
    >
      <form className="ui-form-grid" onSubmit={trimite}>
        {camp('titlu', 'Numele grinzii', { 'data-focus': true } as object)}
        {camp('etaj', 'Etajul (opțional)', { list: 'etaje-grinda-noua' })}
        {camp('numar', 'Deschideri (1–20)', { inputMode: 'numeric' })}
        {camp('lungime', 'Lungimea unei deschideri, m', { inputMode: 'decimal' })}
        <datalist id="etaje-grinda-noua">
          {proiect?.etaje.map((e) => (
            <option key={e} value={e} />
          ))}
        </datalist>
        <button type="submit" hidden />
      </form>
    </Dialog>
  );
}
