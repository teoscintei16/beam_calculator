import { type FormEvent, useState } from 'react';
import { RulerDimensionLine } from 'lucide-react';
import { useActiune } from '@/api/folosire';
import { mergiLa } from '@/comune/navigare';
import { anuntaEroarea } from '@/comune/notificari';
import { Buton, Gol } from '@/comune/ui';
import { citesteNumar } from './panou/CampNumar';

/** Proiect fără grinzi: se adaugă una de mână sau se importă din ETABS. */
export function GrindaNoua() {
  const adauga = useActiune('grinda.adauga_manuala');
  const [d, setD] = useState({ titlu: 'G1', etaj: '', numar: '1', lungime: '5' });
  const lungime = citesteNumar(d.lungime);
  const trimite = (e: FormEvent) => {
    e.preventDefault();
    if (!lungime) return;
    adauga.mutate({ titlu: d.titlu, etaj: d.etaj, numar: Number(d.numar), lungime }, { onSuccess: (g) => mergiLa('grinda', { id: g.id }), onError: anuntaEroarea });
  };
  const camp = (k: keyof typeof d, eticheta: string, mod?: 'decimal' | 'numeric') => (
    <label className="ui-field"><span>{eticheta}</span><input inputMode={mod} value={d[k]} onChange={(e) => setD({ ...d, [k]: e.target.value })} /></label>
  );
  return (
    <Gol pictograma={<RulerDimensionLine size={28} />} titlu="Proiectul nu are grinzi"
      actiune={
        <form className="grinda-noua" onSubmit={trimite}>
          {camp('titlu', 'Numele grinzii')}
          {camp('etaj', 'Etajul')}
          {camp('numar', 'Deschideri', 'numeric')}
          {camp('lungime', 'Lungimea unei deschideri, m', 'decimal')}
          <Buton type="submit" fel="principal" disabled={!d.titlu.trim() || !lungime || !(Number(d.numar) >= 1) || adauga.isPending}>Adaugă grinda</Buton>
          <Buton onClick={() => mergiLa('etaj')}>Importă din ETABS</Buton>
        </form>
      }>
      Adaugă una de mână sau alege grinzile de pe planul etajului.
    </Gol>
  );
}
