import { FileText } from 'lucide-react';
import { definesteModul } from '@/comune/modul';
import { locCurent, mergiLa } from '@/comune/navigare';
import { EcranRaport } from './EcranRaport';

export default definesteModul({
  cheie: 'raport',
  titlu: 'Raport',
  pictograma: FileText,
  ordine: 50,
  modul: 'raport',
  Ecran: EcranRaport,
  comenzi: (ctx) => [
    {
      id: 'raport-grinda',
      titlu: 'Raportul grinzii deschise',
      grup: 'Raport',
      tasta: 'Ctrl+P',
      f: () => {
        const { ecran, parametri } = locCurent();
        const id = ecran === 'grinda' ? (parametri.id ?? ctx.proiect.grinzi[0]?.id) : undefined;
        mergiLa('raport', id === undefined ? {} : { id });
      },
    },
    {
      id: 'raport-proiect',
      titlu: 'Raportul întregului proiect',
      grup: 'Raport',
      tasta: 'Ctrl+Shift+P',
      f: () => mergiLa('raport', { id: '' }),
    },
    ...ctx.proiect.grinzi.map((g) => ({
      id: `raport-${g.id}`,
      titlu: `Raportul grinzii ${g.titlu}`,
      grup: 'Raport',
      detaliu: g.etaj,
      f: () => mergiLa('raport', { id: g.id }),
    })),
  ],
});
