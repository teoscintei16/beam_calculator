/** Ordinea grinzilor în listă și la săgeți: etajele de sus în jos, iar pe etaj ordinea din proiect. Fără React. */
import type { Da } from '@/api/punte';
import type { RezumatGrinda } from '@/api/tipuri';
import { faraDiacritice } from '@/comune/formatare';
import type { Stare } from '@/comune/ui';

export type Filtru = Stare | 'toate';
export const FILTRE: readonly (readonly [Filtru, string])[] = [
  ['toate', 'Toate'], ['nu', 'Nu trec'], ['atentie', 'Cu atenționări'], ['necalculata', 'Necalculate'], ['ok', 'Verificate'],
];

export function inOrdine({ grinzi, etaje }: Pick<Da<'proiect.stare'>, 'grinzi' | 'etaje'>): RezumatGrinda[] {
  const ordine = [...new Set([...etaje, ...grinzi.map((g) => g.etaj)])];
  return ordine.flatMap((e) => grinzi.filter((g) => g.etaj === e));
}

/** Fiecare cuvânt scris trebuie să apară în nume, etichete, etaj sau secțiune: „b12 e3”. */
export function cauta(grinzi: readonly RezumatGrinda[], text: string, filtru: Filtru): RezumatGrinda[] {
  const cuvinte = faraDiacritice(text).split(/\s+/).filter(Boolean);
  return grinzi.filter((g) => {
    if (filtru !== 'toate' && g.stare !== filtru) return false;
    const t = faraDiacritice(`${g.titlu} ${g.etichete} ${g.etaj} ${g.sectiune}`);
    return cuvinte.every((c) => t.includes(c));
  });
}

export const numara = (grinzi: readonly RezumatGrinda[], filtru: Filtru) =>
  filtru === 'toate' ? grinzi.length : grinzi.filter((g) => g.stare === filtru).length;

/** După ce se recunoaște aceeași grindă pe alt etaj: etichetele, chiar dacă are alt nume. */
const identitate = (g: RezumatGrinda) => (g.etichete || g.titlu).trim().toLowerCase();
export const peAlteEtaje = (g: RezumatGrinda, grinzi: readonly RezumatGrinda[]) =>
  grinzi.filter((x) => x.id !== g.id && identitate(x) === identitate(g));
