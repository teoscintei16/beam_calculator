import { ArrowLeftRight } from 'lucide-react';
import { definesteModul } from '@/comune/modul';
import { mergiLa } from '@/comune/navigare';
import { EcranComparare } from './EcranComparare';

export default definesteModul({
  cheie: 'comparare',
  titlu: 'Import și export de grinzi',
  pictograma: ArrowLeftRight,
  ordine: 70,
  modul: 'comparare',
  inBara: false,
  Ecran: EcranComparare,
  comenzi: () => [
    {
      id: 'comparare-import',
      titlu: 'Importă grinzi din alt proiect',
      grup: 'Proiect',
      tasta: 'Ctrl+I',
      f: () => mergiLa('comparare', { fila: 'import' }),
    },
    {
      id: 'comparare-export',
      titlu: 'Exportă grinzi ca proiect nou',
      grup: 'Proiect',
      f: () => mergiLa('comparare', { fila: 'export' }),
    },
  ],
});
