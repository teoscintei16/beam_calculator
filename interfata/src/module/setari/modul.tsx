import { Settings } from 'lucide-react';
import { definesteModul } from '@/comune/modul';
import { locCurent, mergiLa } from '@/comune/navigare';
import { comutaTema, materialeImplicite } from './actiuni';
import { pornesteChestionarul } from './chestionar';
import { EcranSetari } from './EcranSetari';

export default definesteModul({
  cheie: 'setari',
  titlu: 'Setări',
  pictograma: Settings,
  ordine: 90,
  Ecran: EcranSetari,
  comenzi: ({ aplicatie, proiect }) => [
    {
      id: 'comuta-tema',
      titlu: 'Comută tema deschisă / închisă',
      grup: 'Setări',
      tasta: 'Ctrl+T',
      f: () => void comutaTema(),
    },
    ...(proiect.grinzi.length
      ? [
          {
            id: 'materiale-implicite',
            titlu: 'Materialele grinzii deschise devin implicite',
            grup: 'Setări',
            f: () => void materialeImplicite(locCurent(), proiect.grinzi),
          },
        ]
      : []),
    ...(aplicatie.module.chestionar
      ? [
          {
            id: 'chestionar',
            titlu: 'Chestionarul preferințelor de armare',
            grup: 'Chestionar',
            f: () => void pornesteChestionarul(false),
          },
          {
            id: 'chestionar-continua',
            titlu: 'Chestionar: grinzi continue',
            grup: 'Chestionar',
            f: () => void pornesteChestionarul(true),
          },
        ]
      : []),
    {
      id: 'setari-module',
      titlu: 'Module și profiluri',
      grup: 'Setări',
      f: () => mergiLa('setari', { sectiune: 'module' }),
    },
    {
      id: 'setari-reguli',
      titlu: 'Reguli de armare',
      grup: 'Setări',
      f: () => mergiLa('setari', { sectiune: 'reguli' }),
    },
    {
      id: 'setari-antet',
      titlu: 'Date pentru raport',
      grup: 'Setări',
      f: () => mergiLa('setari', { sectiune: 'antet' }),
    },
  ],
});
