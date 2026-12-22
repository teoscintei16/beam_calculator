/** Ce declară un ecran (`src/module/<nume>/modul.tsx`). Cadrul le descoperă singur. */
import type { ComponentType } from 'react';
import type { LucideIcon } from 'lucide-react';
import type { Da } from '@/api/punte';
import type { Parametri } from './navigare';

export interface Context {
  proiect: Da<'proiect.stare'>;
  aplicatie: Da<'aplicatie.stare'>;
}
export interface Comanda {
  id: string;
  titlu: string;
  grup: string;
  detaliu?: string;
  tasta?: string; // ex. „Ctrl+R”; funcționează și direct, nu doar din paletă
  f: () => void;
}
export interface ModulInterfata {
  cheie: string;
  titlu: string;
  pictograma: LucideIcon;
  ordine: number;
  /** Cheia din CATALOG (aplicatie/module.py) care îl pornește sau oprește. */
  modul?: string;
  /** false = nu apare în bara de sus (se ajunge la el din alt ecran). */
  inBara?: boolean;
  Ecran: ComponentType<{ parametri: Parametri }>;
  comenzi?: (context: Context) => Comanda[];
}
export const definesteModul = (m: ModulInterfata) => m;
