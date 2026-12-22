/** Căutarea din Setări: toate cuvintele, fără diacritice. */
import { faraDiacritice } from '@/comune/formatare';

export function potriveste(cautat: string, ...texte: string[]): boolean {
  const unde = faraDiacritice(texte.join(' '));
  return faraDiacritice(cautat)
    .split(/\s+/)
    .filter(Boolean)
    .every((c) => unde.includes(c));
}
