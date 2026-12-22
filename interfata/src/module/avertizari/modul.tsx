import { TriangleAlert } from 'lucide-react';
import { definesteModul } from '@/comune/modul';
import { mergiLa } from '@/comune/navigare';
import { EcranAvertizari } from './EcranAvertizari';

export default definesteModul({
  cheie: 'avertizari',
  titlu: 'Avertizări',
  pictograma: TriangleAlert,
  ordine: 60,
  modul: 'avertizari',
  Ecran: EcranAvertizari,
  comenzi: () => [
    {
      id: 'avertizari-toate',
      titlu: 'Toate avertizările proiectului',
      grup: 'Avertizări',
      tasta: 'Ctrl+Shift+A',
      f: () => mergiLa('avertizari'),
    },
  ],
});
